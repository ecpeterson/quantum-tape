// Optional observation of the reference kernel immediately after port
// selection. Counts the cycles the clocked design would take on the
// same window. Neither matching decisions nor messages are modified.
// trace[0] = total fast clocks; trace[1] = vertices provisioned.
int *trace = nullptr;
int visible = 0;
void count_service(const vector<Cell> &cells, const int *hits, int commit) const {
    vector<unsigned char> seen(cells.size());
    vector<int> jobs;
    for (int i = 0; i < commit; ++i) {
        seen[i] = 1;
        jobs.push_back(i);
    }
    int cycles = 1 + commit; // IDLE and ROOTS
    int sweep = 0;
    bool mixed = false;
    for (size_t pos = 0; pos < jobs.size(); ++pos) {
        int i = jobs[pos];
        const auto &a = cells[i];
        int lines = 0, nr = 0;
        for (auto p : table[hits[i]]) {
            if (p.v >= visible) continue;
            ++lines;
            if (a.count == 8 && hits[a.dst[7]] == p.v) break;
        }
        for (int k = 0; k < a.count; ++k) {
            int j = a.dst[k];
            nr += a.back[k] >= 0;
            if (!seen[j]) {
                seen[j] = 1;
                jobs.push_back(j);
            }
        }
        mixed |= nr > 1;
        // BASE, SITE, LINK, one FETCH and SCAN per route line,
        // one INSERT per occupied port.
        cycles += 3 + 2 * ((lines + 15) / 16) + a.count;
        sweep += 2 + max(1, a.count); // CLEAR, SWEEP and UPDATE
    }
    cycles += (mixed ? 15 : 3) * jobs.size();
    if (mixed) {
        cycles += 2 * sweep + 1 + commit;
        vector<unsigned char> checked(commit);
        for (int root = 0; root < commit; ++root) {
            if (checked[root]) continue;
            const auto &a = cells[root];
            if (none_of(a.back, a.back + a.count, [](int k){ return k >= 0; })) continue;
            int v[6] = {root}, n = 1;
            bool abort = false;
            for (int i = 0; i < n && !abort; ++i) {
                const auto &b = cells[v[i]];
                for (int k = 0; k < b.count; ++k) {
                    ++cycles;
                    if (b.back[k] < 0) continue;
                    int j = b.dst[k];
                    if (find(v, v+n, j) != v+n) continue;
                    if (n == 6 || j < root) {
                        abort = true;
                        break;
                    }
                    v[n++] = j;
                }
                if (!abort) ++cycles;
            }
            if (abort || n < 3) continue;
            for (int i = 0; i < n; ++i)
                if (v[i] < commit) checked[v[i]] = 1;
            cycles += n + 11; // MATRIX, SOLVE, nine DP levels, result
        }
    }
    trace[0] = cycles + commit + 1; // CHARGE and FINISH
    trace[1] = int(jobs.size());
}
