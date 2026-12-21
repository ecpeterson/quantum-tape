// Compile complete resident box pages at radii 2, 4 and optionally 8.
// Only radius 8 has an integer halo. The order of vertex IDs,
// adjacency lists and free exits matches walk_stream_forest.StreamForest.
#include <algorithm>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>

namespace {

struct Node {
    int t, x, y;
    std::vector<std::pair<int,int>> edges;
    int exit = -1;
};

struct Path {
    int root, label, exit, tag;
};

struct Forest {
    std::vector<Node> vertices;
    std::vector<Path> path;
    std::vector<int> queue;
    std::vector<int> mark;
    int epoch = 0;

    explicit Forest(int n): vertices(n), path(n), mark(n) {}

    // Each member is a vertex ID followed by a six-bit page offset.
    // The list is in ID order, so the index of a root gives its rank.
    void route(const std::vector<int>& core, int b, int period, int side) {
        if (core.empty()) return;
        epoch += 2;
        for (int pin: core) mark[pin>>6] = epoch;
        // At b=4 unmarked neighbors in the one-bin graph halo are
        // traversable. They never get ranks or become starting roots.
        const int first = core.front();
        const auto& v0 = vertices[first>>6];
        const int halo = b/4, width = side*b+2*halo;
        const int t0 = (v0.t/b+((first>>4)&3)+1-side)*b - halo;
        const int x0 = ((v0.x/b+((first>>2)&3)+1-side)*b - halo + period)%period;
        const int y0 = (v0.y/b+(first&3)+1-side)*b - halo;
        auto inside = [&](const Node& v) {
            return v.t>=t0 && v.t<t0+width && v.y>=y0 && v.y<y0+width &&
                   (v.x-x0+period)%period < width;
        };
        int tag = 0;
        for (int pin: core) {
            ++tag;
            int root = pin>>6;
            if (mark[root]!=epoch) continue;
            queue.clear();
            queue.push_back(root);
            mark[root] = epoch+1;
            path[root] = {root,0,-1,tag};
            int best = vertices.size(), exit = -1;
            for (size_t i=0; i<queue.size(); ++i) {
                int u = queue[i];
                if (vertices[u].exit >= 0 && u < best) {
                    best = u;
                    exit = path[u].label ^ vertices[u].exit;
                }
                for (auto [v,mask]: vertices[u].edges) {
                    if (mark[v]!=epoch && (!halo || mark[v]>epoch || !inside(vertices[v])))
                        continue;
                    mark[v] = epoch+1;
                    queue.push_back(v);
                    path[v] = {root, path[u].label ^ mask, -1, tag};
                }
            }
            for (int u: queue) path[u].exit = exit;
        }
    }

    // All boxes have four cells on each axis. Add three empty bins
    // before the time and y origins, and wrap x at the circumference.
    std::vector<std::vector<int>> groups(int b, int period, int side) const {
        int t = 0, x = period/b, y = 0;
        for (const auto& v: vertices) {
            t = std::max(t,v.t/b+side);
            y = std::max(y,v.y/b+side);
        }
        std::vector<std::vector<int>> cells(t*x*y);
        for (int u=0; u<int(vertices.size()); ++u) {
            const auto& v = vertices[u];
            for (int dt=0; dt<side; ++dt)
                for (int dx=0; dx<side; ++dx)
                    for (int dy=0; dy<side; ++dy) {
                        int cx = (v.x/b+dx)%x;
                        int index = ((v.t/b+dt)*x+cx)*y+v.y/b+dy;
                        cells.at(index).push_back((u<<6)|(dt<<4)|(dx<<2)|dy);
                    }
        }
        return cells;
    }

    void emit(int period, int start, int cut, int stop, std::vector<std::ofstream>& out) {
        std::vector<Path> lifts;
        for (int u=0; u<int(vertices.size()); ++u) lifts.push_back({u,0,-1,0});
        for (size_t j=0; j<out.size(); ++j) {
            int b = 1<<j;
            // Smaller cells nest exactly, so the tentative root remains
            // in the larger cell and in each of its 64 proposals.
            for (const auto& cell: groups(b,period,1)) {
                route(cell,b,period,1);
                // Neighboring cells can share halo nodes. Consume the
                // routes for this core before reusing the scratch space.
                for (int pin: cell) {
                    auto& lift = lifts[pin>>6];
                    auto p = path[lift.root];
                    lift.root = p.root;
                    lift.label ^= p.label;
                }
            }
            std::vector<uint64_t> words((stop-start)*64);
            for (const auto& cube: groups(b,period,4)) {
                route(cube,b,period,4);
                for (int pin: cube) {
                    int u = pin>>6;
                    if (u<start || u>=stop) continue;
                    auto p = path[lifts[u].root];
                    uint64_t mask = lifts[u].label ^ p.label ^ (p.exit<0 ? 0 : p.exit);
                    uint64_t tag = p.exit<0 ? p.tag : 0;
                    if (tag>=65536 || mask>=(1u<<28)) throw std::runtime_error("word overflow");
                    words[pin-64*start] = (tag<<42) | (mask<<(u<cut ? 14 : 0));
                }
            }
            out[j].write(reinterpret_cast<const char*>(words.data()), words.size()*8);
        }
    }
};
} // namespace

int main(int argc, char** argv) {
    if (argc!=3 && argc!=4) return 1;
    std::ios::sync_with_stdio(false);
    std::cin.tie(nullptr);
    std::vector<std::ofstream> files(argc-1);
    for (int i=0; i<argc-1; ++i) {
        files[i].exceptions(std::ios::failbit|std::ios::badbit);
        files[i].open(argv[i+1], std::ios::binary);
    }
    std::cin.exceptions(std::ios::failbit|std::ios::badbit);
    for (;;) {
        int n, period, start, cut, stop;
        std::cin >> n;
        if (!n) break;
        std::cin >> period >> start >> cut >> stop;
        Forest forest(n);
        for (auto& v: forest.vertices) std::cin >> v.t >> v.x >> v.y;
        for (;;) {
            int u,v,label;
            std::cin >> u;
            if (u<0) break;
            std::cin >> v >> label;
            if (v<0) {
                int& first = forest.vertices.at(u).exit;
                if (first<0) first = label;
            } else {
                forest.vertices.at(u).edges.emplace_back(v,label);
                forest.vertices.at(v).edges.emplace_back(u,label);
            }
        }
        forest.emit(period,start,cut,stop,files);
    }
    for (auto& f: files) f.close();
}
