// Local alternative for the two-tick input layer. Rows in the three
// banks correspond to t-2 (about to expire), t-1 and the new input t.
// Compile the local wiring once for each of the two stride parities.
struct Stencil {
    struct Edge {
        int u, v;
    };
    int w, h, n;
    std::vector<std::vector<int>> adj;
    std::vector<Edge> one, two, claims;

    Stencil(int w, int h, int gait, int phase) : w(w), h(h), n(w * h), adj(5 * n) {
        // Include a ghost comparison at each end. A two-edge path may
        // have a canceled middle vertex one round outside the buffer.
        auto join = [&](int i, int t, int x, int y) {
            if (x < 0 || x >= w || y < 0 || y >= h || t >= 5)
                return;
            int j = t * n + x * h + y;
            adj[i].push_back(j);
            adj[j].push_back(i);
        };
        for (int t = 0; t < 5; ++t) {
            bool up = gait == 2 || (gait == 1 && ((phase + t + 1) & 1));
            for (int x = 0; x < w; ++x)
                for (int y = 0; y < h; ++y) {
                    int i = t * n + x * h + y;
                    join(i, t, x + 1, y);
                    join(i, t, x + 1, y + (x % 2 ? 1 : -1));
                    join(i, t + 1, x, y);
                    if (gait >= 0) {
                        join(i, t + 1, x, y + (up ? 1 : -1));
                        for (int dx : {-1, 1})
                            join(i, t + 1, x + dx, y + (x % 2) + int(up) - 1);
                    }
                }
        }
        for (int i = n; i < 2 * n; ++i) {
            std::vector<int> seen = {i};
            auto insert = [&](std::vector<Edge> &table, int j) {
                if (j <= i || j >= 4 * n || std::find(seen.begin(), seen.end(), j) != seen.end())
                    return;
                seen.push_back(j);
                table.push_back({i - n, j - n});
            };
            for (int j : adj[i])
                insert(one, j);
            for (int j : adj[i])
                for (int k : adj[j])
                    insert(two, k);
        }
        // A two-step path from a boundary check to the third column
        // is evidence that the latter can close on that same side. Record
        // it before a candidate endpoint is consumed. Include same-slice
        // evidence in bank B, since it can be consumed by an A--B link.
        auto claim = [&](int from, int to) {
            int x = from / h, y = to % n / h;
            if ((x == 0 && y == 2) || (x == w - 1 && y == w - 3)) {
                claims.push_back({from, to});
                if (to < n)
                    claims.push_back({from + n, to + n});
            }
        };
        for (auto e : two) {
            claim(e.u, e.v);
            if (e.v < n)
                claim(e.v, e.u);
        }
        // A color is a set of disjoint links with the same direction.
        // All sites of a color act simultaneously. No serial raster pass.
        auto color = [&](Edge e) {
            int x = e.u / h, y = e.u % h, dx = (e.v % n) / h - x, dy = e.v % h - y;
            int stripe = e.v >= n ? 0 : (dx ? (x / dx) % 2 : (y / dy) % 2);
            return std::make_tuple(e.v / n, dx, dy, stripe);
        };
        for (auto list : {&one, &two})
            std::sort(list->begin(), list->end(),
                      [&](Edge a, Edge b) { return color(a) < color(b); });
        std::vector<std::vector<int>> local(2 * n);
        for (int i = 0; i < 2 * n; ++i)
            for (int j : adj[i + n])
                if (j >= n && j < 4 * n)
                    local[i].push_back(j - n);
        adj.swap(local);
    }
};

struct LocalInput final : Slice {
    const Stencil *stencils;
    std::vector<Bits> q, single, few, rim;
    int n, h;
    explicit LocalInput(const Stencil *s)
        : stencils(s), q(3 * s->n), single(2 * s->n), few(2 * s->n), rim(3 * s->n), n(s->n),
          h(s->h) {}
    void advance(Bits *input, int t, Bits &cut) override {
        started = true;
        const Stencil &s = stencils[t & 1];
        std::copy_n(input, n, q.data() + 2 * n);
        for (int i = 0; i < 2 * n; ++i) {
            if (!q[i]) {
                single[i] = few[i] = 0;
                continue;
            }
            Bits a = 0, b = 0, c = 0;
            for (int j : s.adj[i]) {
                Bits f = q[j];
                c |= b & f;
                b |= a & f;
                a |= f;
            }
            single[i] = ~b;
            few[i] = ~c;
        }
        for (auto e : s.claims)
            rim[e.v] |= q[e.u] & q[e.v];
        // Take unit edges first. A vertex with one choice has priority,
        // then one with two choices. Degrees are frozen for this update.
        for (int k = 0; k < 3; ++k)
            for (auto e : s.one) {
                Bits pair = q[e.u] & q[e.v];
                if (k == 0)
                    pair &= single[e.u] | single[e.v];
                if (k == 1)
                    pair &= few[e.u] | few[e.v];
                q[e.u] ^= pair;
                q[e.v] ^= pair;
            }
        for (auto e : s.two) {
            // A younger hit could yet have a direct partner. A one-step
            // boundary exit for u beats taking that hit two steps away.
            if (e.v >= n && (e.u < h || e.u >= n - h))
                continue;
            Bits pair = q[e.u] & q[e.v];
            q[e.u] ^= pair;
            q[e.v] ^= pair;
        }
        present = 0;
        for (int i = 0; i < n; ++i) {
            // The claim selects a side, even if the opposite boundary
            // is closer (overlapping boundary regions at d=5).
            Bits marked = q[i] & rim[i];
            Bits direct = (i < 2 * h || i >= n - 2 * h) ? (q[i] ^ marked) : 0;
            if (i >= n - 2 * h)
                cut ^= direct;
            if (i / h == s.w - 3)
                cut ^= marked;
            Bits sink = direct | marked;
            input[i] = q[i] ^ sink;
            rim[i] = rim[i + n];
            rim[i + n] = rim[i + 2 * n];
            rim[i + 2 * n] = 0;
            q[i] = q[i + n];
            q[i + n] = q[i + 2 * n];
            present |= q[i] | q[i + n];
        }
    }
};
