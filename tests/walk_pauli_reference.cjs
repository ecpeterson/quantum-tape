// A test-only JavaScript reference evolves a Pauli difference from a valid noiseless Stim record.
// No hidden errors, raw readouts, or known observables go into match().
const WalkMath = (() => {
  const bit = {X:1, Z:2, Y:3};
  const xor = (indices, values) => indices.reduce((a,i) => a ^ values[i], 0);
  function run(m, faults) {
    const injections = new Map();
    for (const [t,q,p] of faults) {
      if (!injections.has(t)) injections.set(t, []);
      injections.get(t).push([q, bit[p]]);
    }
    const frame = new Uint8Array(m.coords.length), times = [], changes = [];
    const raw = m.sample.slice();
    let index = 0;
    for (const [t,layer] of m.layers.entries()) {
      for (const [op,...qs] of layer) {
        if (op === 'CX') {
          for (let i = 0; i < qs.length; i += 2) {
            const a = qs[i], b = qs[i+1];
            frame[b] ^= frame[a] & 1;
            frame[a] ^= frame[b] & 2;
          }
        } else if (op === 'R' || op === 'RX') for (const q of qs) frame[q] = 0;
      }
      for (const [q,e] of injections.get(t) || []) frame[q] ^= e;
      // Last chance to see an error on the qubit being retired.
      times.push(frame.slice());
      for (const [op,...qs] of layer) if (op === 'M' || op === 'MX') {
        for (const q of qs) {
          const flip = op === 'M' ? frame[q] & 1 : frame[q] >> 1;
          if (flip) { changes.push(index); raw[index] ^= 1; }
          frame[q] = 0;
          index++;
        }
      }
    }
    if (index !== m.measurements.length) throw Error('Measurement order mismatch');
    const events = [];
    m.checks.forEach((ids,i) => { if (xor(ids, raw) !== xor(ids, m.sample)) events.push(i); });
    const actual = m.observables.reduce((a,ids,i) => a | ((xor(ids, raw) ^ xor(ids, m.sample)) << i), 0);
    const matching = match(m, events);
    const predicted = matching?.reduce((a,i) => a ^ m.edges[i][3], 0);
    return {faults, raw, times, changes, events, actual, matching, predicted,
            failed:matching ? Boolean(predicted ^ actual) : null};
  }

  // Propagate a parity of readouts backwards through the noiseless Clifford
  // gates. A readout inserts its Pauli; a compatible reset ends that factor.
  // The slice is after a reset/CX and just before a readout, just like run().
  function support(m, ids) {
    const terms=new Map(), times=new Map();
    for(const i of ids){
      const [t,q,b]=m.measurements[i];
      if(!terms.has(t))terms.set(t,[]);
      terms.get(t).push([q,bit[b]]);
    }
    const last=Math.max(...terms.keys()), earliest=Math.min(...terms.keys());
    const row=new Uint8Array(m.coords.length);
    let first=last;
    for(let t=last;t>=0;t--){
      for(const [q,p] of terms.get(t)||[])row[q]^=p;
      if(row.some(Boolean)){times.set(t,row.slice());first=t;}
      for(const [op,...qs] of m.layers[t]){
        if(op==='CX'){
          for(let i=0;i<qs.length;i+=2){
            const a=qs[i],b=qs[i+1];
            row[b]^=row[a]&1;
            row[a]^=row[b]&2;
          }
        }else if(op.startsWith('R'))for(const q of qs){
          if(row[q] && row[q]!==bit[op==='R'?'Z':'X'])throw Error('Incompatible reset on a deterministic flow');
          row[q]=0;
        }
      }
      if(t<=earliest&&!row.some(Boolean))break;
    }
    if(row.some(Boolean))throw Error('Open input on a deterministic flow');
    return {times,first,last};
  }

  function graph(m) {
    if (!m.adj) {
      m.adj = m.detectors.map(() => []);
      m.edges.forEach(([a,b,cost],i) => {
        if (a >= 0) m.adj[a].push([b,cost,i]);
        if (b >= 0) m.adj[b].push([a,cost,i]);
      });
    }
    return m.adj;
  }

  // Dijkstra over detector vertices. The virtual boundary is a sink. Reusing
  // it is free in the matching, never as an intermediate physical shortcut.
  function distances(adj, start) {
    const dist = new Float64Array(adj.length).fill(Infinity);
    const prev = new Map(), heap = [[0,start]];
    let boundary = Infinity;
    dist[start] = 0;
    while (heap.length) {
      const [cost,u] = heap[0], last = heap.pop();
      if (heap.length) {
        let j = 0;
        while (j*2+1 < heap.length) {
          let k = j*2+1;
          if (k+1 < heap.length && heap[k+1][0] < heap[k][0]) k++;
          if (last[0] <= heap[k][0]) break;
          heap[j] = heap[k]; j = k;
        }
        heap[j] = last;
      }
      if (cost > dist[u]) continue;
      for (const [v,w,id] of adj[u]) {
        const d = cost+w;
        if (v < 0) {
          if (d < boundary) { boundary = d; prev.set(-1,[u,id]); }
        } else if (d < dist[v]) {
          dist[v] = d; prev.set(v,[u,id]);
          let j = heap.length;
          while (j && heap[(j-1)>>1][0] > d) {
            heap[j] = heap[(j-1)>>1]; j = (j-1)>>1;
          }
          heap[j] = [d,v];
        }
      }
    }
    return {dist,boundary,prev};
  }

  // Same additive independent-edge model as PyMatching. Exact subset DP for
  // small interactive edits, including odd event counts at open boundaries.
  function match(m, events) {
    if (!events.length) return [];
    if (events.length > 128) return null;
    const adj = graph(m);
    const paths = events.map(i => distances(adj,i));
    // A pair more expensive than sending both ends to their own boundary
    // cannot improve the optimum. Split at those gaps before the subset DP.
    const unseen = new Set(events.keys()), result = [];
    while (unseen.size) {
      const first = unseen.values().next().value;
      unseen.delete(first);
      const group = [first];
      for (const i of group) {
        for (const j of unseen) {
          const w = paths[i].dist[events[j]];
          if (Number.isFinite(w) && w <= paths[i].boundary + paths[j].boundary) {
            group.push(j);
            unseen.delete(j);
          }
        }
      }
      if (group.length > 18) return null;
      group.sort((i,j)=>i-j);
      result.push(...pair(group.map(i=>events[i]),group.map(i=>paths[i])));
    }
    const odd = new Set();
    for (const id of result) {
      if (odd.has(id)) odd.delete(id); else odd.add(id);
    }
    return Array.from(odd);
  }

  function pair(events, paths) {
    const best = new Map([[0,[0,-1]]]);
    function solve(mask) {
      if (best.has(mask)) return best.get(mask)[0];
      const i = 31-Math.clz32(mask), rest = mask ^ (1<<i), a = paths[i];
      let cost = a.boundary + solve(rest), partner = -1;
      for (let j=0; j<i; ++j) if (rest & (1<<j)) {
        const w = a.dist[events[j]];
        if (!Number.isFinite(w)) continue;
        const alt = w + solve(rest ^ (1<<j));
        if (alt < cost) { cost = alt; partner = j; }
      }
      best.set(mask,[cost,partner]);
      return cost;
    }
    let mask = (1 << events.length)-1;
    if (!Number.isFinite(solve(mask))) throw Error('No finite recovery for detector set');
    const chain = new Set();
    while (mask) {
      const i = 31-Math.clz32(mask), j = best.get(mask)[1];
      mask ^= 1 << i;
      if (j >= 0) mask ^= 1 << j;
      let v = j < 0 ? -1 : events[j];
      while (v !== events[i]) {
        const [u,id] = paths[i].prev.get(v);
        if (chain.has(id)) chain.delete(id); else chain.add(id);
        v = u;
      }
    }
    return Array.from(chain);
  }

  function randomFaults(m, p, rng=Math.random) {
    const result = [];
    m.layers.forEach((layer,t) => {
      for (const [op,...qs] of layer) {
        if (op === 'CX') {
          for (let i=0; i<qs.length; i+=2) if (rng() < p) {
            const code = 1+Math.floor(15*rng());
            if (code & 3) result.push([t,qs[i],'IXZY'[code & 3]]);
            if (code >> 2) result.push([t,qs[i+1],'IXZY'[code >> 2]]);
          }
        } else for (const q of qs) if (rng() < p) result.push([t,q,op.endsWith('X')?'Z':'X']);
      }
    });
    return result;
  }
  return {run, support, graph, match, randomFaults, xor};
})();
if (typeof module !== 'undefined') module.exports = WalkMath;
