// Sparse simulator of a synchronous finite-radius decoder.
// The constructor only needs the *static* graph. All operations after
// compilation depend on occupancy bits and fixed local links. The sparse
// vectors below avoid executing idle cells in the numerical experiments.
#include <algorithm>
#include <array>
#include <cstdint>
#include <queue>
#include <tuple>
#include <unordered_map>
#include <vector>

namespace {
#ifndef OFFER_PORTS
#define OFFER_PORTS 8
#endif
constexpr int K = OFFER_PORTS, INF = 10000000;
using Word = std::array<uint64_t, 5>;
using namespace std;
void add(Word &a, const Word &b) {
    for (int i = 0; i < 5; ++i)
        a[i] ^= b[i];
}

struct Edge {
    int v, c, l;
};
struct Path {
    int v;
    uint16_t gain, cost;
    int l;
};
struct Cell {
    int count = 0, best = -1, mate = -1;
    int dst[K], back[K], gain[K], msg[K], next[K], label[K];
    bool done = false;
};

struct Net {
    int n;
    vector<vector<Edge>> adj;
    vector<Word> labels;
    vector<int> boundary, price, depth;
    vector<vector<Path>> table;
    vector<int> index;
    int bound = 0, fan = 0, span = 0;
    long long links = 0;
    bool small = false;
    Net(int n_, int m, const int *data, int tags, const Word *masks, int r, bool near)
        : n(n_), adj(n), labels(masks, masks + tags), boundary(n, 0), price(n, INF), depth(n, 0),
          table(n), index(n, -1) {
        // One permanently grounded termination per site. Offline cost and
        // path to the cheapest boundary. A boundary cannot relay messages.
        priority_queue<pair<int, int>, vector<pair<int, int>>, greater<pair<int, int>>> q;
        for (int i = 0; i < m; ++i) {
            int u = data[4 * i], v = data[4 * i + 1], w = data[4 * i + 2], l = data[4 * i + 3];
            if (v < 0) {
                price[u] = w;
                boundary[u] = l;
                depth[u] = 1;
                q.emplace(w, u);
            } else {
                adj[u].push_back({v, w, l});
                adj[v].push_back({u, w, l});
            }
        }
        while (!q.empty()) {
            auto [cost, u] = q.top();
            q.pop();
            if (price[u] != cost)
                continue;
            for (auto e : adj[u])
                if (cost + e.c < price[e.v]) {
                    price[e.v] = cost + e.c;
                    boundary[e.v] = combine(boundary[u], e.l);
                    depth[e.v] = depth[u] + 1;
                    q.emplace(price[e.v], e.v);
                }
        }
        if (*max_element(price.begin(), price.end()) >= INF) {
            bound = -1;
            return;
        }
        bound = *max_element(depth.begin(), depth.end());
        // Min-plus relaxation for r hops. Freeze after every step so
        // only causal paths compete. A tie uses the first path in
        // compiler order. Both ends use the same path and cost.
        vector<int> dist(n, INF), tag(n), seen;
        vector<Edge> front, next;
        for (int u = 0; u < n; ++u) {
            seen.clear();
            front.clear();
            front.push_back({u, 0, 0});
            dist[u] = 0;
            tag[u] = 0;
            seen.push_back(u);
            for (int step = 0; step < r; ++step) {
                next.clear();
                for (auto v : front)
                    for (auto e : adj[v.v]) {
                        int w = v.c + e.c;
                        if (w >= dist[e.v])
                            continue;
                        if (dist[e.v] == INF)
                            seen.push_back(e.v);
                        dist[e.v] = w;
                        tag[e.v] = combine(v.l, e.l);
                        next.push_back({e.v, w, tag[e.v]});
                    }
                front.swap(next);
            }
            for (int v : seen) {
                int gain = price[u] + price[v] - dist[v];
                if (v > u && gain > 0) {
                    span = max(span, gain);
                    Path p = {v, uint16_t(gain), uint16_t(dist[v]), tag[v]};
                    table[u].push_back(p);
                    p.v = u;
                    table[v].push_back(p);
                }
                dist[v] = INF;
            }
        }
        for (auto &row : table) {
            sort(row.begin(), row.end(), [near](Path a, Path b) {
                if (near && a.cost != b.cost)
                    return a.cost < b.cost;
                if (a.gain != b.gain)
                    return a.gain > b.gain;
                if (a.cost != b.cost)
                    return a.cost < b.cost;
                return a.v < b.v;
            });
            fan = max(fan, int(row.size()));
            links += row.size();
        }
    }

    // Intern XORs that survive a path relaxation.
    int combine(int a, int b) {
        if (!a)
            return b;
        if (!b)
            return a;
        if (a == b)
            return 0;
        if (a > b)
            swap(a, b);
        uint64_t key = (uint64_t(a) << 32) | uint32_t(b);
        auto it = combo.find(key);
        if (it != combo.end())
            return it->second;
        Word w = labels[a];
        add(w, labels[b]);
        int t = int(labels.size());
        labels.push_back(w);
        combo[key] = t;
        return t;
    }
    unordered_map<uint64_t, int> combo;

    // Exchange partners between two adjacent groups (a pair or a
    // singleton). Only actions chosen by both groups can commit.
    // Ties at both ends use the same order. Each action increases
    // total savings strictly, even at a fixed point of the message rule.
    struct Move {
        int delta = 0, gain = 0, i = 0, j = 0, k = 0, p = -1, q = -1, h = -1;
        bool wins(const Move &b) const {
            return make_tuple(delta, gain, -i, -j) > make_tuple(b.delta, b.gain, -b.i, -b.j);
        }
    };
    void improve(vector<Cell> &c, int rounds, int64_t *stats) {
        const int n = int(c.size());
        vector<Move> best(n);
        auto peer = [&](int i) { return c[i].mate < 0 ? -1 : c[i].dst[c[i].mate]; };
        auto value = [&](int i) { return c[i].mate < 0 ? 0 : c[i].gain[c[i].mate]; };
        for (int t = 0; t < rounds; ++t) {
            fill(best.begin(), best.end(), Move{});
            for (int i = 0; i < n; ++i) {
                auto &a = c[i];
                int p = peer(i);
                for (int k = 0; k < a.count; ++k) {
                    int j = a.dst[k];
                    if (a.back[k] < 0 || j <= i || j == p)
                        continue;
                    int q = peer(j), h = -1;
                    int delta = a.gain[k] - value(i) - value(j);
                    if (p >= 0 && q >= 0) {
                        for (int l = 0; l < c[p].count; ++l)
                            if (c[p].dst[l] == q && c[p].back[l] >= 0) {
                                h = l;
                                delta += c[p].gain[l];
                                break;
                            }
                    }
                    if (delta <= 0)
                        continue;
                    Move m = {delta, a.gain[k], i, j, k, p, q, h};
                    for (int v : {i, j, p, q})
                        if (v >= 0 && m.wins(best[v]))
                            best[v] = m;
                }
            }
            // Peer ports are static. Reading chosen proposals rather
            // than the live mate array keeps the update synchronous.
            for (int i = 0; i < n; ++i) {
                const Move &m = best[i];
                if (!m.delta || m.i != i || best[m.j].i != i || best[m.j].j != m.j)
                    continue;
                ++stats[14];
                c[i].mate = m.k;
                c[m.j].mate = c[i].back[m.k];
                if (m.p >= 0)
                    c[m.p].mate = m.h;
                if (m.q >= 0)
                    c[m.q].mate = (m.h < 0 ? -1 : c[m.p].back[m.h]);
            }
        }
    }

    // Isolated groups of at most six hits have only 76 possible partial
    // matchings. Explore reciprocal occupied ports only. The lowest ID
    // is the unique leader, and seeing a seventh hit cancels the probe.
    static void six(vector<Cell> &c, int root) {
        array<int, 6> v{root};
        int n = 1;
        for (int i = 0; i < n; ++i) {
            const auto &a = c[v[i]];
            for (int k = 0; k < a.count; ++k) {
                if (a.back[k] < 0) continue;
                int j = a.dst[k];
                if (j < root) return;
                if (find(v.begin(), v.begin() + n, j) != v.begin() + n) continue;
                if (n == 6) return;
                v[n++] = j;
            }
        }
        if (n < 3) return; // Already optimal on singletons and isolated pairs.
        array<int, 6> best{}, pick{};
        int value = 0;
        for (int i = 0; i < n; ++i) {
            const auto &a = c[v[i]];
            best[i] = a.mate;
            if (a.mate >= 0 && a.dst[a.mate] > v[i]) value += a.gain[a.mate];
        }
        auto enumerate = [&](auto &self, unsigned remaining, int gain) -> void {
            if (!remaining) {
                if (gain > value) {
                    value = gain;
                    best = pick;
                }
                return;
            }
            int i = __builtin_ctz(remaining);
            remaining ^= 1u << i;
            pick[i] = -1;
            self(self, remaining, gain);
            const auto &a = c[v[i]];
            for (int k = 0; k < a.count; ++k) {
                if (a.back[k] < 0) continue;
                int j = find(v.begin(), v.begin() + n, a.dst[k]) - v.begin();
                if (!(remaining & (1u << j))) continue;
                pick[i] = k;
                pick[j] = a.back[k];
                self(self, remaining ^ (1u << j), gain + a.gain[k]);
            }
        };
        enumerate(enumerate, (1u << n) - 1, 0);
        for (int i = 0; i < n; ++i) c[v[i]].mate = best[i];
    }

    #include "walk_service.inc"

    void decode(int count, const int *hits, int steps, int passes, int refine, Word &answer,
                int64_t *stats, int *chosen, int commit = -1) {
        if (commit < 0) commit = count;
        vector<Cell> c(count);
        for (int i = 0; i < count; ++i) {
            index[hits[i]] = i;
            if (i < commit) add(answer, labels[boundary[hits[i]]]);
        }
        // Keep the first K occupied neighbors in the fixed priority
        // order. Require *both* ports before trading two terminations.
        for (int i = 0; i < count; ++i) {
            Cell &a = c[i];
            for (auto path : table[hits[i]]) {
                int j = index[path.v];
                if (j < 0)
                    continue;
                if (a.count == K) {
                    ++stats[1];
                    break;
                }
                int k = a.count++;
                a.dst[k] = j;
                a.back[k] = -1;
                a.msg[k] = a.gain[k] = path.gain;
                a.label[k] = path.l;
            }
        }
        for (int i = 0; i < count; ++i) {
            Cell &a = c[i];
            index[hits[i]] = -1;
            int degree = 0;
            for (int k = 0; k < a.count; ++k) {
                Cell &b = c[a.dst[k]];
                for (int h = 0; h < b.count; ++h)
                    if (b.dst[h] == i) {
                        a.back[k] = h;
                        ++degree;
                        break;
                    }
            }
            ++stats[4 + min(8, degree)];
        }
        if (trace) count_service(c, hits, commit);
        for (int t = 0; t < steps; ++t) {
            for (auto &a : c) {
                int x = 0, y = 0, best = -1;
                for (int k = 0; k < a.count; ++k)
                    if (a.back[k] >= 0) {
                        int v = c[a.dst[k]].msg[a.back[k]];
                        if (v > x) {
                            y = x;
                            x = v;
                            best = k;
                        } else
                            y = max(y, v);
                    }
                for (int k = 0; k < a.count; ++k)
                    if (a.back[k] >= 0) {
                        int value = max(0, a.gain[k] - (k == best ? y : x));
                        a.next[k] = (value + a.msg[k]) / 2;
                    }
            }
            for (auto &a : c)
                for (int k = 0; k < a.count; ++k)
                    if (a.back[k] >= 0)
                        a.msg[k] = a.next[k];
        }
        for (int t = 0; t < passes; ++t) {
            for (auto &a : c) {
                a.best = -1;
                if (a.done)
                    continue;
                int value = -1;
                for (int k = 0; k < a.count; ++k)
                    if (a.back[k] >= 0 && !c[a.dst[k]].done) {
                        int v = c[a.dst[k]].msg[a.back[k]];
                        if (v > value) {
                            value = v;
                            a.best = k;
                        }
                    }
            }
            for (int i = 0; i < count; ++i) {
                Cell &a = c[i];
                if (a.done || a.best < 0)
                    continue;
                int j = a.dst[a.best];
                if (i >= j || c[j].best != a.back[a.best])
                    continue;
                a.done = c[j].done = true;
                a.mate = a.best;
                c[j].mate = c[j].best;
                ++stats[2 + (t != 0)];
            }
        }
        stats[0] += count;
        for (auto &a : c)
            if (!a.done && a.best >= 0 && !c[a.dst[a.best]].done)
                ++stats[13];
        if (refine)
            improve(c, refine, stats);
        if (small)
            for (int i = 0; i < commit; ++i) six(c, i);
        for (int i = 0; i < count; ++i) {
            auto &a = c[i];
            if (a.mate < 0)
                continue;
            int j = a.dst[a.mate];
            if (chosen && min(i,j) < commit)
                chosen[i] = j;
            if (i < j && i < commit) {
                add(answer, labels[boundary[hits[i]]]);
                if (j < commit) add(answer, labels[boundary[hits[j]]]);
                add(answer, labels[a.label[a.mate]]);
            }
        }
    }
};
} // namespace

extern "C" void *make_net(int n, int m, const int *edges, int tags, const Word *labels, int radius,
                          int near, int64_t *summary) {
    auto *g = new Net(n, m, edges, tags, labels, radius, near);
    summary[0] = g->bound;
    summary[1] = g->fan;
    summary[2] = g->span;
    summary[3] = g->links;
    return g;
}
extern "C" void free_net(Net *g) { delete g; }
extern "C" void enable_six(Net *g) { g->small = true; }
extern "C" void service_trace(Net *g, int visible, int *trace) {
    g->visible = visible;
    g->trace = trace;
}
extern "C" int retire_hits(Net *g, int count, int *live, int end, int seam,
                           int steps, int passes, int refine, Word *answer, int64_t *stats) {
    if (!count || live[0] >= end) return count;
    int commit = lower_bound(live, live+count, end)-live;
    vector<int> chosen(count, -1);
    g->decode(count, live, steps, passes, refine, *answer, stats, chosen.data(), commit);
    int n=0;
    for(int j=commit; j<count; ++j) {
        if(chosen[j]<0) live[n++]=live[j];
        else if (live[j]>=seam) ++stats[15];
    }
    return n;
}
// Only the first commit hits expire. Reconsider every younger hit except
// the partners of those that expire. Each unseen detector bit is read once.
extern "C" void slide(Net *g, int batch, const int *begin, const int *hits,
                      int steps, int passes, int refine, Word *result, int64_t *stats,
                      int *kept, const int *cuts, int nt, int delay, int stride) {
    vector<int> live;
    for(int i=0; i<batch; ++i) {
        live.clear();
        int r=begin[i];
        for(int t=0; t<nt; t+=stride) {
            int stop = cuts[t+delay+1];
            while(r<begin[i+1] && hits[r]<stop) live.push_back(hits[r++]);
            int end = cuts[min(t+stride,nt)];
            int n = retire_hits(g, live.size(), live.data(), end, cuts[nt],
                                steps, passes, refine, &result[i], stats);
            if (g->trace) g->trace += 2;
            live.resize(n);
        }
        while(r<begin[i+1]) live.push_back(hits[r++]);
        kept[begin[i]+i]=int(live.size());
        copy(live.begin(), live.end(), kept+begin[i]+i+1);
    }
    g->trace = nullptr;
}
extern "C" void offers(Net *g, int batch, const int *begin, const int *hits, int steps, int passes,
                       int refine, Word *result, int64_t *stats, int *chosen) {
    for (int i = 0; i < batch; ++i)
        g->decode(begin[i + 1] - begin[i], hits + begin[i], steps, passes, refine, result[i], stats,
                  chosen ? chosen + begin[i] : nullptr);
}
extern "C" void routes(Net *g, int *data) {
    for (int i = 0; i < g->n; ++i)
        for (auto p : g->table[i]) {
            *data++ = i;
            *data++ = p.v;
        }
}
extern "C" int arcs(Net *g, int *data) {
    for (int i = 0; i < g->n; ++i)
        for (auto p : g->table[i]) {
            *data++ = i;
            *data++ = p.v;
            *data++ = p.gain;
            *data++ = p.cost;
            *data++ = p.l;
        }
    return int(g->labels.size());
}
extern "C" void masks(Net *g, Word *output, int *roots) {
    copy(g->labels.begin(), g->labels.end(), output);
    copy(g->boundary.begin(), g->boundary.end(), roots);
}
