// Replay each distinct stage layout with unlimited slots. The halo banks
// can see different proposals for a ghost hit. Compute erasures locally.
#define WALK_FILTER_NO_MAIN
#include "walk_filter_sweep.cpp"
#include <functional>
#include <iterator>
#include <numeric>

using Hits = vector<unsigned>;
struct Stage { unsigned level, banks, halo; };

// Occupancy immediately before CLOSE. A younger member of a winner
// leaves when its oldest peer is due. The release cell itself counts.
// A stalled bank cannot accept a new row until this one has retired.
unsigned peak_slots(const Hits& hits,const Hits& oldest,unsigned cell,unsigned wait) {
    if(hits.empty()) return 0;
    vector<unsigned> live(graph[hits.back()].t/cell+wait+1);
    unsigned peak=0;
    for(unsigned i=0;i<hits.size();i++){
        unsigned start=graph[hits[i]].t/cell;
        unsigned end=graph[hits[oldest[i]]].t/cell+wait;
        if(start>end || end>start+wait) throw runtime_error("invalid slot lifetime");
        for(unsigned t=start;t<=end;t++) peak=max(peak,++live[t]);
    }
    return peak;
}

void measure(const Stage& stage,const Channels& ch,const Box* box,
             const Hits& hits,const Hits& survivors) {
    unsigned width=period/stage.banks;
    unsigned cell=box ? 1u<<(stage.level-1) : 1;
    for(unsigned bank=0;bank<stage.banks;bank++){
        Hits local;
        unsigned reads=0;
        for(auto u:hits){
            auto &v=graph[u];
            if((v.x+period+stage.halo-bank*width)%period>=width+2*stage.halo) continue;
            local.push_back(u);
            // TRIM probes the first absent entry with 4 requests in flight.
            reads+=box ? 64u : min(48u,5+(ch.directory[ch.pin[v.channel]]&63));
        }
        Hits oldest(local.size());
        iota(oldest.begin(),oldest.end(),0u);
        Packet ignored{};
        auto left=box ? boxes(*box,cell,local,ignored,oldest.data())
                      : physical(ch,local,ignored,1,oldest.data());
        // The bank forwards only its own survivors. Their IDs must match
        // the same slice of the unpartitioned decoder's output.
        auto owned=[&](unsigned u){return graph[u].x/width==bank;};
        Hits a,b;
        copy_if(left.begin(),left.end(),back_inserter(a),owned);
        copy_if(survivors.begin(),survivors.end(),back_inserter(b),owned);
        if(a!=b) throw runtime_error("bank changed home survivors");
        cout<<" "<<local.size()<<" "<<reads<<" "<<peak_slots(local,oldest,cell,box ? 6 : 4);
    }
}

int main(int argc,char**argv) {
    if(argc<6 || (argc-3)%3) return 1;
    const string root=argv[1];
    Channels ch(root+"/physical");
    Box small(root+"/boxes/1"), large(root+"/boxes/2");
    optional<Box> outer(in_place,root+"/boxes/3");
    load_graph(root+"/noise/graph",ch,small,large,outer);
    if(!is_sorted(graph.begin(),graph.end(),[](auto& a,auto& b){ return a.t<b.t; }))
        throw runtime_error("detector order");
    const Box* tables[]={nullptr,&small,&large,&*outer};
    vector<Stage> stages;
    for(int i=3;i<argc;i+=3){
        Stage s{unsigned(stoul(argv[i])),unsigned(stoul(argv[i+1])),unsigned(stoul(argv[i+2]))};
        if(s.level>3 || !s.banks || period%s.banks || s.halo>=period)
            throw runtime_error("invalid placement");
        stages.push_back(s);
    }
    for(const string& path:{root+"/holdout/shots.txt",string(argv[2])}){
        ifstream shots(path);
        if(!shots) throw runtime_error(path);
        unsigned k,j,n;
        while(shots>>k>>j>>n){
            Packet mask;
            for(auto& w:mask) if(!(shots>>w)) throw runtime_error("short packet");
            array<Hits,5> hits;
            hits[0].resize(n);
            for(auto& u:hits[0]) if(!(shots>>u) || u>=graph.size()) throw runtime_error("bad id");
            if(adjacent_find(hits[0].begin(),hits[0].end(),greater_equal<unsigned>())!=hits[0].end())
                throw runtime_error("unordered hits");
            hits[1]=physical(ch,hits[0],mask,1);
            for(unsigned l=1;l<=3;l++) hits[l+1]=boxes(*tables[l],1u<<(l-1),hits[l],mask);
            cout<<k<<" "<<j;
            for(auto& h:hits) cout<<" "<<h.size();
            for(auto w:mask) cout<<" "<<w;
            for(auto& s:stages) measure(s,ch,tables[s.level],hits[s.level],hits[s.level+1]);
            cout<<"\n";
        }
        if(!shots.eof()) throw runtime_error("unexpected data");
    }
}
