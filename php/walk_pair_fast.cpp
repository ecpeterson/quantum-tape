// Optional CPU implementation of walk_box_decoder.Boxes, count arbitration.
// Mirrors its two BFS traversals. Losing boxes need parity only, so their
// path search can wait until all the votes have been counted.
#include <algorithm>
#include <array>
#include <cstdint>
#include <map>
#include <stdexcept>
#include <utility>
#include <vector>

namespace {
using Point = std::array<int, 3>;
using Labels = std::vector<std::pair<int, int>>;
constexpr int shift = 20, mask = (1 << shift) - 1;

struct Block {
    int start, dy, size, inputs, outputs;
    const int *pos, *offsets, *arcs, *prev, *next;
};
struct Cell {
    std::vector<int> roots;
    Labels labels;
    int count = 0, best = 0, choice = -1;
};
struct Item {
    Point center;
    int cell;
};
struct Step {
    int v, parent, block, label;
};

class Graph {
    const Block *blocks;
    int period, through;
    std::vector<std::vector<unsigned char>> flags;
    std::vector<int> queue;
    std::vector<Step> tree;

    unsigned char &mark(int v) { return flags[v >> shift][v & mask]; }
    Point pos(int v) const {
        const Block &b = blocks[v >> shift];
        const int *p = b.pos + 3 * (v & mask);
        return {p[0] + b.start, p[1], p[2] + b.dy};
    }
    template <typename F> void neighbors(int v, const F &visit) {
        // Canonical vertex, then the successor's copy on the shared cut.
        // Preserve adjacency order, including physical parallel-edge ties.
        auto scan = [&](int u) {
            int k = u >> shift, i = u & mask;
            const Block &b = blocks[k];
            for (int j = b.offsets[i]; j < b.offsets[i + 1]; ++j) {
                int w = b.arcs[2 * j];
                if (w >= 0)
                    w = w < b.inputs ? b.prev[w] : (k << shift) + w;
                visit(w, k, b.arcs[2 * j + 1]);
            }
        };
        scan(v);
        const Block &b = blocks[v >> shift];
        int j = (v & mask) - (b.size - b.outputs);
        if (j >= 0 && b.next[j] >= 0)
            scan(b.next[j]);
    }

    // The only values carried across calls are in Cell. Every mark is
    // restored, including after an odd component invalidates a proposal.
    bool route(const std::vector<int> &roots, Point lo, int size, int halo, bool finish,
               Cell *out) {
        constexpr int hit = 1, seen = 2, routed = 4;
        auto inside = [&](int v, int h) {
            auto p = pos(v);
            int x = p[1] - lo[1] + h;
            if (x < 0)
                x += period;
            if (x >= period)
                x -= period;
            return p[0] <= through && p[0] >= lo[0] - h && p[0] < lo[0] + size + h &&
                   p[2] >= lo[2] - h && p[2] < lo[2] + size + h && x < size + 2 * h;
        };
        for (int v : roots)
            mark(v) = hit;
        for (int seed : roots) {
            if (!mark(seed))
                continue;
            queue.clear();
            queue.push_back(seed);
            mark(seed) |= seen;
            int root = seed, end = -1, eb = 0, el = 0, odd = 0;
            for (size_t i = 0; i < queue.size(); ++i) {
                int u = queue[i];
                odd ^= mark(u) & hit;
                if (u < root && inside(u, 0))
                    root = u;
                neighbors(u, [&](int v, int block, int label) {
                    if (v < 0) {
                        if (end < 0 || u < end) {
                            end = u;
                            eb = block;
                            el = label;
                        }
                    } else if (!(mark(v) & seen) && inside(v, halo)) {
                        mark(v) |= seen;
                        queue.push_back(v);
                    }
                });
            }
            if (finish && odd && end < 0) {
                for (int v : queue)
                    mark(v) = 0;
                for (int v : roots)
                    mark(v) = 0;
                return false;
            }
            if (out) {
                if (finish && odd) {
                    mark(end) ^= hit;
                    if (el)
                        out->labels.emplace_back(eb, el);
                }
                tree.clear();
                tree.push_back({root, -1, 0, 0});
                mark(root) |= routed;
                for (size_t i = 0; i < tree.size(); ++i) {
                    int u = tree[i].v;
                    neighbors(u, [&](int v, int block, int label) {
                        if (v >= 0 && (mark(v) & (seen | routed)) == seen) {
                            mark(v) |= routed;
                            tree.push_back({v, u, block, label});
                        }
                    });
                }
                for (size_t i = tree.size() - 1; i > 0; --i) {
                    auto s = tree[i];
                    if (mark(s.v) & hit) {
                        mark(s.parent) ^= hit;
                        if (s.label)
                            out->labels.emplace_back(s.block, s.label);
                    }
                }
                if (mark(root) & hit)
                    out->roots.push_back(root);
            }
            for (int v : queue)
                mark(v) = 0;
        }
        return true;
    }

  public:
    Graph(const Block *blocks, int n, int period, int through)
        : blocks(blocks), period(period), through(through), flags(n) {
        for (int i = 0; i < n; i++)
            flags[i].resize(blocks[i].size);
    }

    int decode(const int *hits, int count, const int *levels, int nlevels, int *words,
               int *winners) {
        std::map<Point, Cell> live;
        for (int j = 0; j < count; ++j) {
            auto &cell = live[pos(hits[j])];
            cell.roots.push_back(hits[j]);
            ++cell.count;
        }
        for (int j = 0; j < nlevels; ++j) {
            int r = levels[j], b = r / 2, halo = b / 4;
            std::map<Point, Cell> parents;
            for (auto &[point, cell] : live) {
                auto p = point;
                for (int &u : p)
                    u = (u / b) * b;
                auto &parent = parents[p];
                parent.count += cell.count;
                parent.roots.insert(parent.roots.end(), cell.roots.begin(), cell.roots.end());
                parent.labels.insert(parent.labels.end(), cell.labels.begin(), cell.labels.end());
            }
            live.clear();
            std::vector<Item> items;
            std::vector<Cell *> cells;
            items.reserve(64 * parents.size());
            for (auto &[p, cell] : parents) {
                auto roots = std::move(cell.roots);
                cell.roots.clear();
                route(roots, p, b, halo, false, &cell);
                int k = int(cells.size());
                cells.push_back(&cell);
                for (int dt = -b; dt <= 2 * b; dt += b)
                    for (int dx = -b; dx <= 2 * b; dx += b)
                        for (int dy = -b; dy <= 2 * b; dy += b)
                            items.push_back(
                                {{p[0] + dt, (p[1] + dx + period) % period, p[2] + dy}, k});
            }
            std::sort(items.begin(), items.end(),
                      [](auto &a, auto &b) { return a.center < b.center; });
            // The winner must be first in (-surviving count, center) for
            // each of its cells, even against proposals that themselves lose.
            std::vector<std::pair<int, int>> valid;
            std::vector<int> roots;
            auto lift = [&](int i, int end, Cell *out) {
                roots.clear();
                for (int h = i; h < end; ++h) {
                    auto &s = cells[items[h].cell]->roots;
                    roots.insert(roots.end(), s.begin(), s.end());
                }
                auto lo = items[i].center;
                for (int &v : lo)
                    v -= r;
                return route(roots, lo, 2 * r, halo, true, out);
            };
            for (int i = 0, end; i < int(items.size()); i = end) {
                int weight = 0;
                for (end = i; end < int(items.size()) && items[end].center == items[i].center;
                     ++end)
                    weight += cells[items[end].cell]->count;
                bool improves = false;
                for (int h = i; h < end; ++h)
                    if (cells[items[h].cell]->best < weight)
                        improves = true;
                if (!improves || !lift(i, end, nullptr))
                    continue;
                valid.emplace_back(i, end);
                for (int h = i; h < end; ++h) {
                    Cell &c = *cells[items[h].cell];
                    if (weight > c.best) {
                        c.best = weight;
                        c.choice = i;
                    }
                }
            }
            winners[j] = 0;
            for (auto [i, end] : valid) {
                bool win = true;
                for (int h = i; h < end; ++h)
                    if (cells[items[h].cell]->choice != i)
                        win = false;
                if (!win)
                    continue;
                Cell result;
                if (!lift(i, end, &result))
                    throw std::logic_error("changed validity");
                ++winners[j];
                for (auto [block, label] : result.labels)
                    words[block] ^= label;
                for (int h = i; h < end; ++h) {
                    Cell &c = *cells[items[h].cell];
                    c.count = 0;
                    for (auto [block, label] : c.labels)
                        words[block] ^= label;
                }
            }
            for (auto &[p, c] : parents)
                if (c.count)
                    live.emplace(p, std::move(c));
            if (live.empty())
                break;
        }
        return int(live.size());
    }
};
} // namespace

extern "C" int solve(const Block *blocks, int n, int period, int through, const int *hits,
                     int count, const int *levels, int nlevels, int *words, int *winners) {
    try {
        return Graph(blocks, n, period, through)
            .decode(hits, count, levels, nlevels, words, winners);
    } catch (...) {
        return -1;
    }
}
