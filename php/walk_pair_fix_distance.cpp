// Exact test for a silent, nonzero signed sum of up to four rows.
// If the row intersection graph has a perfect matching, compare the
// two adjacent pairs by syndrome. Otherwise a connected four-row
// graph is a star: its center is the disjoint union of three leaves.
#include <cstdint>
#include <vector>
#include <algorithm>

namespace {
struct Row {
    int v[4];
    int mask;
    int size() const {
        int n = 0;
        while (n < 4 && v[n] >= 0) ++n;
        return n;
    }
};
static_assert(sizeof(Row) == 5*sizeof(int32_t));

// Both supports contain w. Count their pair only once, at their first
// common detector. Earlier entries in a cannot be -1 by sorted padding.
bool first_shared(const Row &a, const Row &b, int w) {
    for (int u : a.v) {
        if (u == w) return true;
        if (std::find(b.v, b.v+4, u) != b.v+4) return false;
    }
    return false;
}

struct Entry {
    uint64_t key;
    int first;
    int second;
    int stamp;
};

uint64_t mix(uint64_t i) {
    i += 0x9e3779b97f4a7c15ULL;
    i = (i ^ (i >> 30)) * 0xbf58476d1ce4e5b9ULL;
    i = (i ^ (i >> 27)) * 0x94d049bb133111ebULL;
    return i ^ (i >> 31);
}

// Each bucket is isolated to one surviving pivot. A collision between
// unequal syndromes cannot mask unequal labels. It can only result in
// a false alarm, rejected by the caller's exact witness check.
struct Index {
    std::vector<Entry> slots;
    const Row *rows;
    int *witness;
    int epoch = 0;

    int mask(int i) const { return i < 0 ? 0 : rows[i].mask; }
    bool insert(uint64_t key, int a, int b) {
        size_t i = key & (slots.size() - 1);
        while (slots[i].stamp == epoch) {
            const Entry &old = slots[i];
            if (old.key == key) {
                if ((mask(old.first)^mask(old.second)) == (mask(a)^mask(b))) return true;
                witness[0]=old.first; witness[1]=old.second;
                witness[2]=a; witness[3]=b;
                return false;
            }
            i = (i+1) & (slots.size()-1);
        }
        slots[i] = {key, a, b, epoch};
        return true;
    }
};
}

extern "C" int check_four(int n, int count, const Row *rows, int *witness, uint64_t *counts) {
    std::vector<std::vector<int>> incident(n);
    std::vector<uint64_t> keys(count);
    size_t maximum = 0;
    for (int i=0; i<count; ++i) {
        const Row &a=rows[i];
        int k = a.size();
        if (!k || a.mask < 0) return -1;
        for (int j=0; j<4; ++j) {
            int v=a.v[j];
            if (j>=k) {
                if (v!=-1) return -1;
                continue;
            }
            if (v>=n || (j && v<=a.v[j-1])) return -1;
            incident[v].push_back(i);
            maximum=std::max(maximum,incident[v].size());
            keys[i] ^= mix(v);
        }
    }
    // Bound per pivot: at most maximum singles, at most three choices
    // of a shared vertex for each, at most maximum partners there.
    size_t capacity = 1;
    while (capacity < 2*maximum*(1+3*maximum)) capacity *= 2;
    Index index{std::vector<Entry>(capacity), rows, witness};

    for (int pivot=0; pivot<n; ++pivot) {
        ++index.epoch;
        for (int i : incident[pivot]) {
            const Row &a=rows[i];
            if (a.v[0] == pivot && !index.insert(keys[i], i, -1)) return 1;
            for (int w : a.v) {
                if (w < 0) break;
                if (w==pivot) continue;
                for (int j : incident[w]) {
                    const Row &b=rows[j];
                    // Emit each nonempty symmetric difference once,
                    // at its minimum hit, via the first common hit.
                    int k=0;
                    while (k<4 && a.v[k]==b.v[k]) ++k;
                    if (k==4 || a.v[k]!=pivot || (b.v[k]>=0 && b.v[k]<pivot)) continue;
                    if (!first_shared(a,b,w)) continue;
                    ++counts[0];
                    if (!index.insert(keys[i]^keys[j],i,j)) return 1;
                }
            }
        }
    }
    // For centers of size <=4 and three nonempty disjoint leaves,
    // at least two leaves are singletons. This also handles the
    // two-leaf case by the pair-vs-single test above.
    std::vector<int> single(n,-1);
    for (int i=0; i<count; ++i) if (rows[i].size()==1) single[rows[i].v[0]]=i;
    for (int i=0; i<count; ++i) {
        const Row &a=rows[i];
        int k=a.size();
        if (k<3) continue;
        for (int u=0;u<k;++u) for (int v=u+1;v<k;++v) {
            int f=single[a.v[u]], g=single[a.v[v]];
            if (f<0 || g<0) continue;
            int rest[2]={-1,-1};
            int t=0;
            for (int s=0;s<k;++s) if (s!=u && s!=v) rest[t++]=a.v[s];
            for (int j : incident[rest[0]]) {
                const Row &b=rows[j];
                if (b.v[0]!=rest[0] || b.v[1]!=rest[1] || b.v[2]!=-1) continue;
                ++counts[1];
                if (a.mask^rows[f].mask^rows[g].mask^b.mask) {
                    witness[0]=i; witness[1]=f; witness[2]=g; witness[3]=j;
                    return 1;
                }
            }
        }
    }
    return 0;
}
