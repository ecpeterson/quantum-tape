// Full-resolution, open-boundary streaming memory decoder.
// One bit per independent shot. The algorithm is specified in Sections
// 6.2, 6.3, 6.8 of Selub, Bhardwaj and Lake (arXiv:2609.11457v2).
// Match the numerical code's direction priority and phase convention.
#include <algorithm>
#include <atomic>
#include <cstdint>
#include <cstring>
#include <memory>
#include <thread>
#include <tuple>
#include <vector>

namespace {
using Bits = uint64_t;
struct Fields {
    Bits charge, a, b, c; // messages 00, 01, 10
    Bits any() const { return charge | a | b | c; }
};

struct Slice {
    virtual ~Slice() = default;
    Bits present = 0;
    bool started = false;
    // Replace incoming records with promotions for the following slice.
    virtual void advance(Bits *input, int t, Bits &cut) = 0;
};

// N=1 denotes the untimed back wall. Each other layer has N distinct ages.
// Per-site occupancy is stored both by age (one-hot) and as a cached union.
template <int N> class Layer final : public Slice {
    struct Site {
        Fields all, age[N];
        Bits send_x, send_y, hold;
    };

    int w, h, pitch, mode;
    // On the rotated bottom lattice x is 1-based, j=2*y+(x even).
    // The two physical directions are (1,-1) and (1,1) in (x,j).
    inline int offset(int x, int k, int sign) const {
        if (N != 2 || mode <= 0)
            return k ? sign : sign * pitch;
        int dj = k ? sign : -sign;
        return sign * pitch + ((x & 1) ? (dj - 1) / 2 : (dj + 1) / 2);
    }
    std::vector<Site> old, next;

    void drift(Bits &cut) {
        const int mid = w / 2;
        for (int y = 1; y <= h; ++y)
            cut ^= old[w * pitch + y].all.charge;
        // Move away from the central cut, leaving copies of messages
        // at the two central columns but never of the charges.
        std::memmove(&old[pitch], &old[2 * pitch], (mid - 1) * pitch * sizeof(Site));
        std::memmove(&old[(mid + 2) * pitch], &old[(mid + 1) * pitch],
                     (w - mid - 1) * pitch * sizeof(Site));
        for (int i = mid * pitch; i < (mid + 2) * pitch; ++i) {
            // Modes 2 (rotated axes) and -1 (control on rectangular axes)
            // remove the central copies only on the two-tick layer.
            if (N == 2 && (mode == 2 || mode == -1)) {
                old[i] = {};
                continue;
            }
            old[i].all.charge = 0;
            for (auto &f : old[i].age)
                f.charge = 0;
        }
    }

    template <bool ordinary> void directions() {
        for (int x = 1; x <= w; ++x) {
            for (int i = x * pitch + 1; i <= x * pitch + h; ++i) {
                Site &here = old[i];
                Bits mover = here.all.charge;
                if (ordinary && N > 1)
                    mover ^= here.age[N - 1].charge;
                const Site &l = old[i + offset(x, 0, -1)], &d = old[i + offset(x, 1, -1)];
                Bits left = mover & (l.all.a | l.all.b);
                Bits down = mover & (d.all.a | d.all.c);
                Bits tied = left & down;
                if (N > 1 && tied) {
                    // Timed slices use the youngest attracting signal,
                    // favoring x motion at equal age.
                    for (int j = 0; j < N && tied; ++j) {
                        tied &= ~(l.age[j].a | l.age[j].b);
                        Bits younger_y = d.age[j].a | d.age[j].c;
                        left &= ~(tied & younger_y);
                        tied &= ~younger_y;
                    }
                }
                here.send_x = left;
                here.send_y = down & ~left;
                here.hold = mover & ~(left | down);
            }
        }
    }

    template <bool ordinary> void substep(Bits *input) {
        directions<ordinary>();
        Bits charges = 0;
        int ix = 0;
        for (int x = 1; x <= w; ++x) {
            for (int i = x * pitch + 1; i <= x * pitch + h; ++i, ++ix) {
                Site &out = next[i];
                const Site &s = old[i], &l = old[i + offset(x, 0, -1)],
                           &r = old[i + offset(x, 0, 1)], &d = old[i + offset(x, 1, -1)],
                           &u = old[i + offset(x, 1, 1)];
                Bits fresh = 0;
                if (ordinary) {
                    fresh = input[ix];
                    input[ix] = N > 1 ? s.age[N - 1].charge : 0;
                }
                Bits odd = fresh ^ s.hold ^ r.send_x ^ u.send_y;
                charges |= odd;
                // Local erasure of a message requires the absence of
                // both of its other voters. Channel 00 also protects
                // the other two when it survives this test.
                Bits pa = s.all.a & (l.all.a | d.all.a);
                Bits pb = s.all.b & (l.all.b | u.all.b | pa);
                Bits pc = s.all.c & (r.all.c | d.all.c | pa);
                Bits activity = odd | pa | pb | pc;
                if (ordinary)
                    activity |=
                        s.all.charge | l.all.a | d.all.a | l.all.b | u.all.b | r.all.c | d.all.c;
                if (!activity) {
                    if (out.all.any()) {
                        out.all = {};
                        for (auto &f : out.age)
                            f = {};
                    }
                    continue;
                }
                // A fresh charge wins any age competition when the
                // parity of all arrivals is odd. Old charges stay at
                // their age (extra substep) or age by one (ordinary).
                Bits b0 = fresh & odd;
                Fields seen = {b0, b0, b0, b0};
                constexpr int inc = ordinary && N > 1 ? 1 : 0;
                if (inc)
                    out.age[0] = seen;
                for (int j = 0; j < N - inc; ++j) {
                    const Fields &cur = s.age[j];
                    Bits arrivals = (cur.charge & s.hold) | (r.age[j].charge & r.send_x) |
                                    (u.age[j].charge & u.send_y);
                    Bits keep = odd & arrivals & ~seen.charge;
                    Bits src = keep | (ordinary ? cur.charge : 0);
                    Bits a = src, b = src, c = src;
                    if (j < N - 1 || N == 1) {
                        a |= pa & cur.a;
                        b |= pb & cur.b;
                        c |= pc & cur.c;
                    }
                    if (ordinary) {
                        a |= l.age[j].a | d.age[j].a;
                        b |= l.age[j].b | u.age[j].b;
                        c |= r.age[j].c | d.age[j].c;
                    }
                    out.age[j + inc] = {keep, a & ~seen.a, b & ~seen.b, c & ~seen.c};
                    seen.charge |= keep;
                    seen.a |= a;
                    seen.b |= b;
                    seen.c |= c;
                }
                out.all = seen;
                if (N == 1)
                    out.age[0] = seen; // fresh arrivals in the untimed wall
            }
        }
        present = charges;
        old.swap(next);
    }

  public:
    Layer(int width, int height, int m = 0)
        : w(width), h(height), pitch(h + 2), mode(m), old((w + 2) * pitch), next(old.size()) {}
    void advance(Bits *input, int t, Bits &cut) override {
        started = true;
        if (t % 10 == 1)
            drift(cut);
        substep<true>(input);
        substep<false>(nullptr);
        substep<false>(nullptr);
    }
};

#include "walk_bottom.h"

void worker(const Stencil *stencils, int width, int height, int depth, int mode, int rounds,
            int cleanout, int blocks, std::atomic<int> &queue, const Bits *packed, Bits *results) {
    const int plane = width * height;
    std::vector<Bits> input(plane);
    for (;;) {
        int q = queue.fetch_add(1);
        if (q >= blocks)
            return;
        std::vector<std::unique_ptr<Slice>> slices;
        if (stencils)
            slices.emplace_back(new LocalInput(stencils));
        else if (depth >= 2)
            slices.emplace_back(new Layer<2>(width, height, mode));
        if (depth >= 3)
            slices.emplace_back(new Layer<4>(width, height));
        if (depth >= 4)
            slices.emplace_back(new Layer<8>(width, height));
        if (depth >= 5)
            slices.emplace_back(new Layer<16>(width, height));
        if (depth >= 6)
            slices.emplace_back(new Layer<32>(width, height));
        slices.emplace_back(new Layer<1>(width, height));
        const Bits *start = packed + size_t(q) * plane * rounds;
        Bits cut = 0, residual = 0;
        int first = 0;
        for (int t = 0; t < rounds + cleanout; ++t) {
            if (t < rounds)
                std::copy_n(start + size_t(t) * plane, plane, input.data());
            else if (!residual)
                break; // no charges can arise from messages alone
            else {
                // No new input or promotions below the first occupied layer.
                while (first < depth && !slices[first]->present)
                    ++first;
            }
            residual = 0;
            for (int k = first; k < depth; ++k) {
                auto &layer = *slices[k];
                if (!layer.started &&
                    std::none_of(input.begin(), input.end(), [](Bits v) { return v != 0; })) {
                    // There cannot have been any promotions beyond an
                    // untouched slice. Drop this update but keep global time.
                    break;
                }
                layer.advance(input.data(), t, cut);
                residual |= layer.present;
            }
        }
        results[2 * q] = cut;
        results[2 * q + 1] = residual;
    }
}
} // namespace

extern "C" void stream_memory(int w, int h, int depth, int mode, int rounds, int cleanout,
                              int blocks, int threads, const Bits *packed, Bits *results) {
    std::atomic<int> queue{0};
    std::vector<Stencil> wiring;
    if (mode >= 3) {
        for (int t : {0, 1})
            wiring.emplace_back(w, h, mode - 4, t);
    }
    auto run = [&]() {
        worker(wiring.empty() ? nullptr : wiring.data(), w, h, depth, mode, rounds, cleanout,
               blocks, queue, packed, results);
    };
    std::vector<std::thread> pool;
    while (--threads)
        pool.emplace_back(run);
    run();
    for (auto &t : pool)
        t.join();
}
