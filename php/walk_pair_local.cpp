// For every translated cube test whether H^T p = L on all columns whose
// full detector support lies inside.  A column is active on a rectangular
// interval of cube origins (possibly wrapping in x).  A single consistent
// solve for a union of those columns certifies all origins in a block.
#include <algorithm>
#include <array>
#include <cassert>
#include <cstdint>
#include <iterator>
#include <vector>

namespace {
using Point = std::array<int, 3>;
struct Range {
    Point lo, hi;  // inclusive bounds on the cube origin
    int row;
};

struct Test {
    const int* cols;  // four detector ids padded with -1, followed by sign
    std::vector<std::vector<int>> basis;
    std::vector<int> stamp, mask, work, other;
    int version = 0;

    explicit Test(int n, const int* rows) : cols(rows), basis(n), stamp(n), mask(n) {}

    bool consistent(const std::vector<Range>& active) {
        ++version;
        for (const auto& r : active) {
            const int* row = cols + 5 * r.row;
            int label = row[4];
            work.clear();
            for (int i = 0; i < 4 && row[i] >= 0; ++i) work.push_back(row[i]);
            while (!work.empty()) {
                int v = work.back();
                if (stamp[v] != version) {
                    stamp[v] = version;
                    basis[v] = work;
                    mask[v] = label;
                    break;
                }
                label ^= mask[v];
                other.clear();
                const auto& old = basis[v];
                std::set_symmetric_difference(work.begin(), work.end() - 1,
                                              old.begin(), old.end() - 1,
                                              std::back_inserter(other));
                work.swap(other);
            }
            if (work.empty() && label) return false;
        }
        return true;
    }

    bool visit(const std::vector<Range>& active, Point lo, Point hi, int* witness) {
        if (active.empty()) return true;
        int axis = 0;
        for (int i = 1; i < 3; ++i)
            if (hi[i] - lo[i] > hi[axis] - lo[axis]) axis = i;
        if (hi[axis] - lo[axis] <= 5 && consistent(active)) return true;
        if (lo[axis] == hi[axis]) {
            std::copy(lo.begin(), lo.end(), witness);
            return false;
        }
        int mid = lo[axis] + (hi[axis] - lo[axis]) / 2;
        Point a = hi, b = lo;
        a[axis] = mid;
        b[axis] = mid + 1;
        std::vector<Range> child;
        for (const auto& r : active) if (r.lo[axis] <= mid) child.push_back(r);
        if (!visit(child, lo, a, witness)) return false;
        child.clear();
        for (const auto& r : active) if (r.hi[axis] > mid) child.push_back(r);
        return visit(child, b, hi, witness);
    }
};
}  // namespace

extern "C" int check_local(int width, int side, int n, const int* pos,
                           int m, const int* cols, int* witness) {
    if (side < 1 || 2 * side >= width || n < 1 || m < 1) return -1;
    Point lo{pos[0], 0, pos[2]}, hi{pos[0], width - 1, pos[2]};
    std::vector<Range> active;
    active.reserve(m);
    for (int j = 0; j < m; ++j) {
        const int* row = cols + 5 * j;
        if (row[0] < 0 || row[0] >= n) return -1;
        const int* first = pos + 3 * row[0];
        Range r{{first[0], first[1], first[2]}, {first[0], first[1], first[2]}, j};
        for (int k = 1; k < 4 && row[k] >= 0; ++k) {
            if (row[k] <= row[k - 1] || row[k] >= n) return -1;
            for (int i = 0; i < 3; ++i) {
                int x = pos[3 * row[k] + i];
                if (i == 1) {
                    if (x - first[i] > width / 2) x -= width;
                    if (first[i] - x > width / 2) x += width;
                }
                r.lo[i] = std::max(r.lo[i], x);
                r.hi[i] = std::min(r.hi[i], x);
            }
        }
        bool fits = true;
        for (int i = 0; i < 3; ++i) {
            r.lo[i] -= side - 1;
            if (r.lo[i] > r.hi[i]) fits = false;
        }
        if (!fits) continue;
        for (int i : {0, 2}) {
            lo[i] = std::min(lo[i], r.lo[i]);
            hi[i] = std::max(hi[i], r.hi[i]);
        }
        if (r.hi[1] >= 0) active.push_back(r);
        if (r.lo[1] < 0) {
            r.lo[1] += width;
            r.hi[1] += width;
            active.push_back(r);
        }
    }
    Test test(n, cols);
    bool ok = test.visit(active, lo, hi, witness);
    witness[3] = test.version;
    return ok ? 1 : 0;
}

