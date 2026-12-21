// First-scale feasibility oracle for walk_pair_cover.py. Only the open
// template graph is present. In particular no preceding or following
// template can supply an extra path or absorption.
#include <algorithm>
#include <array>
#include <cstdint>
#include <vector>

namespace {
struct Point { int t, x, y; };

class Cover {
    int period;
    const int *pos;
    const std::vector<std::vector<int>> &adj;
    std::vector<uint64_t> seen;
    uint64_t stamp = 0;
    std::vector<int> queue;

    Point point(int v) const {
        return {pos[3*v], pos[3*v+1], pos[3*v+2]};
    }

    // An odd component must reach a true one-ended edge. An edge
    // with its other endpoint outside the core supplies no absorption.
    bool valid(Point lo, const int *hits, int size) {
        ++stamp;
        int remaining = (1 << size) - 1;
        for (int j = 0; j < size; ++j) {
            if (!(remaining & (1 << j))) continue;
            queue.clear();
            queue.push_back(hits[j]);
            seen[hits[j]] = stamp;
            bool odd = false, end = false;
            for (size_t k = 0; k < queue.size(); ++k) {
                int u = queue[k];
                for (int i = j; i < size; ++i) {
                    if (hits[i] == u) {
                        remaining &= ~(1 << i);
                        odd = !odd;
                    }
                }
                if (!remaining && (!odd || end)) return true;
                for (int v : adj[u]) {
                    if (v == -1) {
                        end = true;
                        continue;
                    }
                    if (seen[v] == stamp) continue;
                    seen[v] = stamp;
                    auto [t, x, y] = point(v);
                    if (unsigned(t - lo.t) < 4 && unsigned(y - lo.y) < 4 &&
                        (x - lo.x + period) % period < 4)
                        queue.push_back(v);
                }
            }
            if (odd && !end) return false;
        }
        return true;
    }

public:
    Cover(int width, const int *p, const std::vector<std::vector<int>> &a)
        : period(width), pos(p), adj(a), seen(a.size()) {}

    // Return the offset of the last hit from the lower corner, packed
    // as three two-bit fields. 255 means no 4x4x4 core worked.
    uint8_t witness(const int *hits, int size) {
        Point anchor = point(hits[size-1]), low = anchor, high = anchor;
        for (int j = 0; j < size - 1; ++j) {
            auto [t, x, y] = point(hits[j]);
            if (x - anchor.x > period/2) x -= period;
            if (anchor.x - x > period/2) x += period;
            low = {std::min(t, low.t), std::min(x, low.x), std::min(y, low.y)};
            high = {std::max(t, high.t), std::max(x, high.x), std::max(y, high.y)};
        }
        for (int t = low.t; t >= high.t-3; --t)
            for (int x = low.x; x >= high.x-3; --x)
                for (int y = low.y; y >= high.y-3; --y)
                    if (valid({t,x,y}, hits, size))
                        return 16*(anchor.t-t) + 4*(anchor.x-x) + (anchor.y-y);
        return 255;
    }
};
} // namespace

// Hits are sorted and padded to four entries with -1. No labels or
// candidate order enter the existence test.
extern "C" int cover(int n, int period, const int *pos, int m, const int *edges,
                     int count, const int *rows, uint8_t *codes) {
    if (period < 8) return -1;
    std::vector<std::vector<int>> adj(n);
    for (int i = 0; i < m; ++i) {
        int u = edges[2*i], v = edges[2*i+1];
        if (u < 0 || u >= n || v < u || v >= n) return -1;
        adj[u].push_back(v == u ? -1 : v);
        if (u != v) adj[v].push_back(u);
    }
    Cover graph(period, pos, adj);
    for (int k = 0; k < count; ++k) {
        const int *hits = rows + 4*k;
        int size = 0;
        while (size < 4 && hits[size] >= 0) {
            if (hits[size] >= n || (size && hits[size] <= hits[size-1])) return -1;
            ++size;
        }
        if (!size) return -1;
        codes[k] = graph.witness(hits, size);
    }
    return 0;
}
