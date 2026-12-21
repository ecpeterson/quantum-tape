// Exhaust the mature guarded fine layer on one isolated, fully visible rectangle.
// c++ -std=c++20 -O3 examples/walk_lake_mature.cc -o build/walk_lake_mature
// build/walk_lake_mature
//
// Model: php.walk_lake_live.update_live with guard="isolated", no contraction,
// all ages >= 2, no walls, injections or expiry. Ages can be discarded here.
// Every distance-one and distance-two target is eligible. Longer moves require
// both endpoints to be isolated within two cells. Walks stay in the rectangle.
//
// Bit i represents (u,v) = (i / height, i % height). Lowest bit gives the
// lexicographically first offset from any given source at fixed distance.
// Bitsets below hold cells of a single shot, unlike the Python simulator.

#include <algorithm>
#include <array>
#include <bit>
#include <cstdint>
#include <cstdlib>
#include <initializer_list>
#include <iostream>
#include <random>
#include <stdexcept>
#include <utility>
#include <vector>

using Mask = std::uint32_t;
using Word = std::uint64_t;

static Mask bit(int i) { return Mask{1} << i; }
static int sign(int x) { return (x > 0) - (x < 0); }

// Independent, literal nearest-neighbor search. Visit targets in order so
// equal distances keep the earlier target. Combine destinations by parity.
static Mask reference(Mask state, int height, int radius) {
    auto distance = [height](int i, int j) {
        return std::max(std::abs(j / height - i / height),
                        std::abs(j % height - i % height));
    };
    Mask isolated = state;
    for (Mask a = state; a; a &= a - 1) {
        int i = std::countr_zero(a);
        for (Mask b = state ^ bit(i); b; b &= b - 1) {
            if (distance(i, std::countr_zero(b)) <= 2) {
                isolated ^= bit(i);
                break;
            }
        }
    }
    Mask result = 0;
    for (Mask a = state; a; a &= a - 1) {
        int i = std::countr_zero(a), target = i, best = radius + 1;
        for (Mask b = state ^ bit(i); b; b &= b - 1) {
            int j = std::countr_zero(b), d = distance(i, j);
            if (d > 2 && (!(isolated & bit(i)) || !(isolated & bit(j)))) continue;
            if (d < best) {
                target = j;
                best = d;
            }
        }
        int u = i / height, v = i % height;
        if (best != 1 || target < i) {
            u += sign(target / height - u);
            v += sign(target % height - v);
        }
        result ^= bit(u * height + v);
    }
    return result;
}

struct Chart {
    int height, reach;
    Mask count;
    Mask bottom = 0, top = 0;
    Mask ring[30][6]{};     // exact Chebyshev distances
    Mask toggle[30][30]{};  // XOR out the origin and XOR in the destination

    Chart(int width, int h) : height(h), reach(h - 1), count(bit(width * h)) {
        for (int i = 0; i < width * h; ++i) {
            if (i % h == 0) bottom |= bit(i);
            if (i % h == h - 1) top |= bit(i);
            for (int j = 0; j < width * h; ++j) {
                int x = j / h - i / h, y = j % h - i % h;
                int d = std::max(std::abs(x), std::abs(y));
                ring[i][d] |= bit(j);
                if (d == 1 && j > i) continue;
                toggle[i][j] = bit(i) ^ bit(i + h * sign(x) + sign(y));
            }
        }
    }

    Mask move(Mask state, int radius) const {
        // For distance one only the four negative offsets actually move.
        // Each mask selects sources. All sensors read the original state.
        Mask up = ((state & ~top) << 1);
        Mask down = ((state & ~bottom) >> 1);
        Mask a = state & (up << height);             // (-1, -1)
        Mask held = state ^ a;
        Mask b = held & (state << height);          // (-1,  0)
        held ^= b;
        Mask c = held & (down << height);           // (-1, +1)
        held ^= c;
        Mask d = held & up;                         // ( 0, -1)
        held ^= d;
        Mask out = held ^ (a >> (height + 1)) ^ (b >> height)
                        ^ (c >> (height - 1)) ^ (d >> 1);
        if (radius == 1) return out;

        // Sites with a positive adjacent offset have already chosen to hold.
        Mask rest = held & ~(down | ((state | up | down) >> height));
        Mask alone = rest;
        for (Mask m = rest; m; m &= m - 1) {
            int i = std::countr_zero(m);
            if (Mask targets = state & ring[i][2]) {
                out ^= toggle[i][std::countr_zero(targets)];
                alone ^= bit(i);
            }
        }
        if (radius == 2 || std::popcount(alone) < 2) return out;
        for (Mask m = alone; m; m &= m - 1) {
            int i = std::countr_zero(m);
            for (int r = 3; r <= radius; ++r) {
                if (Mask targets = alone & ring[i][r]) {
                    out ^= toggle[i][std::countr_zero(targets)];
                    break;
                }
            }
        }
        return out;
    }

    Mask finish(Mask first) const { return move(move(first, 2), 1); }
    Mask tick(Mask state) const { return finish(move(state, reach)); }

    void check(Mask state) const {
        for (int r : {reach, 2, 1}) {
            Mask next = move(state, r);
            if (next != reference(state, height, r) ||
                next >= count || std::popcount(next) > std::popcount(state) ||
                std::popcount(next) % 2 != std::popcount(state) % 2)
                throw std::runtime_error("transition check failed");
            state = next;
        }
    }
};

static void print_cells(Mask state, int height) {
    std::cout << "[";
    for (Mask m = state; m; m &= m - 1) {
        int i = std::countr_zero(m);
        if (m != state) std::cout << ", ";
        std::cout << "[" << i / height << ", " << i % height << "]";
    }
    std::cout << "]";
}

static void run(const char* distance, int width, int height,
                std::initializer_list<std::pair<int, int>> witness) {
    Chart chart(width, height);
    std::mt19937 rng(201);
    // All d=7 masks, otherwise a fixed pseudorandom sample.
    constexpr int checks = 65536;
    for (int i = 0; i < checks; ++i)
        chart.check(chart.count == checks ? Mask(i) : rng() & (chart.count - 1));

    // Enumerate all initial states. Equal first-substep outputs have identical
    // futures, so store one bit per such output (at most 128 MiB).
    std::vector<Word> reached(chart.count / 64);
    for (Mask a = 0; a < chart.count; ++a) {
        Mask b = chart.move(a, chart.reach);
        reached[b / 64] |= Word{1} << (b % 64);
    }

    // Count distinct first-substep images, not initial configurations.
    // The first bucket includes zero and singleton inputs already at rest.
    std::array<Mask, 17> counts{};
    int longest = 0;
    Mask images = 0;
    for (Mask i = 0; i < reached.size(); ++i) {
        for (Word m = reached[i]; m; m &= m - 1) {
            Mask b = 64 * i + std::countr_zero(m);
            Mask state = chart.finish(b);
            int n = 1;
            while (std::popcount(state) > 1) {
                if (++n >= int(counts.size()))
                    throw std::runtime_error("more than 16 comparisons needed");
                state = chart.tick(state);
            }
            ++images;
            ++counts[n];
            longest = std::max(longest, n);
        }
    }
    std::cout << "    {\n"
              << "      \"distance\": \"" << distance << "\",\n"
              << "      \"cells\": [" << width << ", " << height << "],\n"
              << "      \"radii\": [" << chart.reach << ", 2, 1],\n"
              << "      \"initial_masks\": " << chart.count << ",\n"
              << "      \"reference_checks\": " << checks << ",\n"
              << "      \"first_substep_images\": " << images << ",\n"
              << "      \"images_by_comparisons_starting_at_one\": [";
    for (int i = 1; i <= longest; ++i) {
        if (i > 1) std::cout << ", ";
        std::cout << counts[i];
    }
    std::cout << "],\n      \"max_comparisons\": " << longest
              << ",\n      \"witness_by_comparison\": [\n";

    // Fixed examples give matching lower bounds independent of enumeration.
    Mask state = 0;
    for (auto [u, v] : witness) state |= bit(u * height + v);
    for (int i = 0; i <= longest; ++i) {
        chart.check(state);
        if ((std::popcount(state) <= 1) != (i == longest))
            throw std::runtime_error("witness does not attain maximum");
        std::cout << "        ";
        print_cells(state, height);
        if (i < longest) std::cout << ",";
        std::cout << "\n";
        state = chart.tick(state);
    }
    std::cout << "      ]\n    }";
}

int main() {
    std::cout << "{\n  \"guard\": \"isolated\",\n  \"minimum_age\": 2,\n"
              << "  \"expiry\": false,\n  \"charts\": [\n";
    run("7", 4, 4, {{0, 0}, {0, 3}, {1, 0}, {2, 0}});
    std::cout << ",\n";
    run("9", 5, 5, {{0, 0}, {0, 1}, {0, 2}, {0, 4}, {1, 0}, {2, 0}, {3, 3}, {4, 0}});
    std::cout << ",\n";
    run(">=11", 5, 6, {{0, 0}, {0, 5}, {1, 2}, {2, 0}, {4, 2}, {4, 4}});
    std::cout << "\n  ]\n}\n";
}
