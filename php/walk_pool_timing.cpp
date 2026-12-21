// Event model for the d=11 four-stage ring. Use the actual survivor IDs,
// including the graph at every join. Check against the cycle logs in Python.
#define WALK_FILTER_NO_MAIN
#include "walk_filter_sweep.cpp"

using Rows = vector<int>;
using Layers = array<Rows,4>;
using Hits = vector<unsigned>;
constexpr int cell[] = {1,1,2,4};
constexpr int padding[] = {4,6,6,6};

struct Layout {
    int level, count, halo;
    Rows delay;
    void scan(const Channels& channels, const Hits& ids, int comparisons){
        const int b = cell[level], width = period/count;
        delay.assign((comparisons+b-1)/b+padding[level],0);
        if(ids.empty()) return;
        Rows work(delay.size());
        // Each anchor tests a center, with one extra clock for each
        // additional member. Earlier hits can share that center for up
        // to three more intervals. A common translation of keys is inert.
        Rows expires(level ? (period/b)*256 : 0);
        for(int bank=0;bank<count;bank++){
            fill(work.begin(),work.end(),0);
            fill(expires.begin(),expires.end(),0);
            for(auto id:ids){
                const auto& v = graph[id];
                if((int(v.x+period)+halo-bank*width)%int(period)>=width+2*halo) continue;
                if(!level){
                    unsigned n = channels.directory[channels.pin[v.channel]]&63;
                    work[v.t] += min(48u,n+5);
                    continue;
                }
                int t = v.t/b;
                for(int x=0;x<4;x++) for(int y=0;y<4;y++){
                    auto key = ((v.x/b+x)%(period/b))*256 + v.y/b+y;
                    for(int k=t;k<t+4;k++) work[k] += 1+(expires[key]>k);
                    expires[key] = t+4;
                }
            }
            for(unsigned t=0;t<work.size();t++)
                if(work[t]) delay[t] = max(delay[t],work[t]+(level ? 3 : 4));
        }
    }
};

struct Clock {
    const array<const Rows*,4>& delay;
    const array<Rows,5>& rows;
    Layers commits;
    int ready[4]{}, last=0, stalls=0, needed=1;

    void receive(int j,int i,int end){
        if(j==4){last=end;return;}
        int ratio=j<2 ? 1 : 2;
        bool final=i+1==int(rows[j].size());
        if(!final && (i+1)%ratio){ready[j]=end+1;return;}
        int start=end+1;
        for(int n=i/ratio;n<=i/ratio+(final ? padding[j] : 0);n++){
            int close=start+1+(*delay[j])[n];
            int k=n-padding[j];
            if(k<0){start=close+2;continue;}
            commits[j][k]=close+1;
            int sent=close+1;
            if(j<3) sent=max(sent,ready[j+1]);
            sent+=rows[j+1][k];
            receive(j+1,k,sent);
            start=sent+2;
        }
        ready[j]=start;
    }

    Clock(const array<const Rows*,4>& cost,const array<Rows,5>& sizes,int clocks,int depth)
            :delay(cost),rows(sizes){
        for(int j=0;j<4;j++) commits[j].resize(rows[j+1].size());
        int length=rows[0].size(),end=-1;
        Rows pop(length);
        for(int i=0;i<length;i++){
            int offer=i*clocks+stalls;
            int push=i>=depth ? max(offer,pop[i-depth]) : offer;
            stalls+=push-offer;
            int issue=max(push+1,end);
            end=max(issue+1,ready[0])+rows[0][i];
            pop[i]=rows[0][i] ? end-1 : issue;
            // With unimpeded offers, all earlier rows through i whose
            // final pop is still pending occupy the FIFO. A same-edge
            // pop frees its entry in time for another push.
            needed=max(needed,min(length,(pop[i]+clocks-1)/clocks)-i);
            receive(0,i,end);
        }
    }

    int spare(int cut,int when) const {
        int done=0;
        for(int j=0;j<4;j++) done=max(done,commits[j].at(cut/cell[j]));
        return when-done;
    }
};

int main(int argc,char** argv){
    if(argc<6) return 1;
    const string root=argv[1];
    const int clocks=stoi(argv[2]),depth=stoi(argv[3]),tail=stoi(argv[4]);
    Channels channels(root+"/physical");
    Box small(root+"/boxes/1"), large(root+"/boxes/2");
    optional<Box> outer(in_place,root+"/boxes/3");
    load_graph(root+"/noise/graph",channels,small,large,outer);
    int length=graph.back().t+1;
    if(period!=84 || length!=5892 || clocks<1 || depth<1) throw runtime_error("expected d=11");
    vector<Layout> stages;
    vector<array<unsigned,4>> placements;
    int arg=5;
    while(arg<argc){
        array<unsigned,4> indices;
        for(int j=0;j<4;j++){
            if(arg+1>=argc) throw runtime_error("incomplete placement");
            int banks=stoi(argv[arg++]),halo=stoi(argv[arg++]);
            if(banks<1 || period%banks || halo<0) throw runtime_error("invalid bank");
            unsigned i=0;
            for(;i<stages.size();i++){
                auto& s=stages[i];
                if(s.level==j && s.count==banks && s.halo==halo) break;
            }
            if(i==stages.size()) stages.push_back({j,banks,halo,{}});
            indices[j]=i;
        }
        placements.push_back(indices);
    }
    unsigned k,i,n;
    while(cin>>k>>i>>n){
        Packet masks;
        for(auto& w:masks) if(!(cin>>w)) throw runtime_error("short packet list");
        array<Hits,5> hits;
        hits[0].resize(n);
        for(auto& u:hits[0]) if(!(cin>>u) || u>=graph.size()) throw runtime_error("bad ID");
        if(!is_sorted(hits[0].begin(),hits[0].end())) throw runtime_error("unordered events");
        hits[1]=physical(channels,hits[0],masks,1);
        hits[2]=boxes(small,1,hits[1],masks);
        hits[3]=boxes(large,2,hits[2],masks);
        hits[4]=boxes(*outer,4,hits[3],masks);
        array<Rows,5> rows;
        for(int j=0;j<=4;j++){
            int b=j ? cell[j-1] : 1;
            rows[j].resize((length+b-1)/b);
            for(auto u:hits[j]) rows[j][graph[u].t/b]++;
        }
        for(auto& stage:stages) stage.scan(channels,hits[stage.level],length);
        cout<<k<<" "<<i;
        for(auto& placement:placements){
            array<const Rows*,4> delays;
            for(int j=0;j<4;j++) delays[j]=&stages[placement[j]].delay;
            Clock free(delays,rows,clocks,length);
            int stalls=0,finish=free.last;
            if(free.needed>depth){
                Clock bounded(delays,rows,clocks,depth);
                stalls=bounded.stalls;
                finish=bounded.last;
                if(!stalls) throw runtime_error("FIFO bound mismatch");
            }
            // Proposed read edges for the prescribed path, even when a
            // larger FIFO would be needed to maintain that input period.
            int selector=length*clocks,packet=selector;
            for(int lap=0;lap<35;lap++){
                int boundary=168*(lap+1);
                if(lap>=2 && lap<=30 && lap%2==0)
                    selector=min(selector,free.spare(168*lap+tail+16,(boundary-27)*clocks-1));
                packet=min(packet,free.spare(min(length-2,boundary+15),(boundary+80)*clocks-1));
            }
            cout<<" "<<free.needed<<" "<<stalls<<" "<<finish<<" "<<selector<<" "<<packet;
        }
        cout<<"\n";
    }
    if(!cin.eof()) throw runtime_error("malformed job record");
}
