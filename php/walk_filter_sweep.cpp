// Fast batch evaluation of the resident memories. No decisions or
// observed channel identities are supplied. Input rows are sorted IDs.
#include <algorithm>
#include <array>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <string>
#include <vector>

using namespace std;
using Word = uint64_t;
using Packet = array<unsigned,36>;
struct Vertex {unsigned lap,t,x,y,channel,box;};
vector<Vertex> graph;
vector<int> index_of;
unsigned period=56, back_bits=10;

template<class T> vector<T> load(const string& name){
    ifstream f(name+".hex");
    vector<T> v;
    Word w;
    while (f>>hex>>w) v.push_back(w);
    if(v.empty() || !f.eof()) throw runtime_error(name);
    return v;
}
struct Box {
    vector<unsigned> pin,page;
    vector<Word> quartet;
    Box(string root): pin(load<unsigned>(root+"/pin")), page(load<unsigned>(root+"/page")),
                      quartet(load<Word>(root+"/quartet")) {}
    Word lookup(unsigned vertex,unsigned offset) const {
        unsigned q=page[16*pin[graph[vertex].box]+(offset>>2)];
        return quartet[4*q+(offset&3)];
    }
};
struct Channels {
    vector<unsigned> pin,directory,slot;
    vector<Word> word;
    Channels(string root): pin(load<unsigned>(root+"/pin")),
        directory(load<unsigned>(root+"/directory")), slot(load<unsigned>(root+"/slot")),
        word(load<Word>(root+"/word")) {}
};
struct Candidate {
    array<int,4> hits;
    unsigned count,lap,label;
};

// In mode 2 hold back ambiguous labels and incomparable overlaps. They
// remain as original hits for the identical two downstream box passes.
// Optional slot accounting. Callers initialize oldest[i] = i. All members
// of a winning proposal retire with its oldest hit, including halo copies.
vector<unsigned> physical(const Channels& ch,const vector<unsigned>& hits,
                          Packet& mask,int mode, unsigned* oldest=nullptr) {
    if(!mode) return hits;
    vector<Candidate> candidates;
    vector<int> best(hits.size(),-1);
    vector<bool> blocked(hits.size(),false);
    for(unsigned i=0;i<hits.size();++i) index_of[hits[i]]=i;
    for(unsigned i=0;i<hits.size();++i){
        unsigned u=hits[i];
        const auto& v=graph[u];
        unsigned dir=ch.directory[ch.pin[v.channel]];
        for(unsigned j=0;j<(dir&63);++j){
            Word w=ch.word[ch.slot[(dir>>6)+j]];
            Candidate c{{int(i)},1,v.lap-unsigned(w>>(3*back_bits+14)),unsigned((w>>(3*back_bits))&16383)};
            bool valid=true;
            for(int k=0;k<3;k++){
                unsigned back=(w>>(back_bits*k))&((1u<<back_bits)-1);
                if(!back) break;
                int h=index_of[u-back];
                if(h<0){valid=false;break;}
                c.hits[c.count++]=h;
            }
            if(!valid) continue;
            for(unsigned k=0;k<c.count;k++){
                int& b=best[c.hits[k]];
                if(b==-1 || c.count>candidates[b].count) b=candidates.size();
            }
            candidates.push_back(c);
        }
    }
    if(mode==2){
        for(const auto& c:candidates) for(unsigned k=0;k<c.count;k++){
            int h=c.hits[k];
            const auto& b=candidates[best[h]];
            auto end=b.hits.begin()+b.count;
            for(unsigned r=0;r<c.count;r++)
                if(find(b.hits.begin(),end,c.hits[r])==end) blocked[h]=true;
            if(b.count==c.count && (c.label!=b.label || (c.label && c.lap!=b.lap)))
                blocked[h]=true;
        }
    }
    vector<bool> erased(hits.size());
    if(mode==4) {
        // A singleton can be one end of a short chain whose middle
        // reports cancelled. Keep both endpoints for the box stage.
        for(unsigned i=0;i<hits.size();i++){
            auto a=graph[hits[i]];
            for(unsigned j=i+1;j<hits.size();j++){
                auto b=graph[hits[j]];
                if(b.t>a.t+2) break;
                unsigned d=(a.x+period-b.x)%period;
                if((d<=2 || d>=period-2) && a.y<=b.y+2 && b.y<=a.y+2)
                    blocked[i]=blocked[j]=true;
            }
        }
    }
    vector<int> owner(hits.size(),-1);
    for(int i=0;i<int(candidates.size());i++){
        const auto& c=candidates[i];
        if(c.count==1 && (mode==3 || (mode==4 && blocked[c.hits[0]]))) continue;
        bool win=true;
        for(unsigned k=0;k<c.count;k++)
            win &= best[c.hits[k]]==i && (mode!=2 || !blocked[c.hits[k]]);
        if(!win) continue;
        for(unsigned k=0;k<c.count;k++) owner[c.hits[k]]=i;
    }
    // Veto an entire provisional claim if it borders an outside hit
    // (mode 5), or only if that hit received no provisional claim
    // (mode 6). One simultaneous pass, no iterative propagation.
    vector<bool> veto(candidates.size());
    if(mode>=5){
        for(unsigned i=0;i<hits.size();i++){
            auto a=graph[hits[i]];
            for(unsigned j=i+1;j<hits.size();j++){
                auto b=graph[hits[j]];
                if(b.t>a.t+2) break;
                unsigned d=(a.x+period-b.x)%period;
                if(owner[i]==owner[j] || (d>2 && d<period-2) || a.y>b.y+2 || b.y>a.y+2) continue;
                if(owner[i]>=0 && (mode==5 || owner[j]<0)) veto[owner[i]]=true;
                if(owner[j]>=0 && (mode==5 || owner[i]<0)) veto[owner[j]]=true;
            }
        }
    }
    for(int i=0;i<int(candidates.size());i++){
        const auto& c=candidates[i];
        if(owner[c.hits[0]]!=i || veto[i]) continue;
        mask.at(c.lap)^=c.label;
        if(oldest){
            int first=*min_element(c.hits.begin(),c.hits.begin()+c.count);
            for(unsigned k=0;k<c.count;k++) oldest[c.hits[k]]=first;
        }
        for(unsigned k=0;k<c.count;k++) erased[c.hits[k]]=true;
    }
    vector<unsigned> left;
    for(unsigned i=0;i<hits.size();i++){
        index_of[hits[i]]=-1;
        if(!erased[i]) left.push_back(hits[i]);
    }
    return left;
}

vector<unsigned> boxes(const Box& box,unsigned b,const vector<unsigned>& hits, Packet& mask,
                       unsigned* oldest=nullptr) {
    // Pack center first, then input index, then offset within the page.
    // Stable lexicographic center order breaks all equal-count ties.
    vector<Word> items;
    items.reserve(hits.size()*64);
    for(unsigned i=0;i<hits.size();i++){
        auto v=graph[hits[i]];
        for(unsigned dt=0;dt<4;dt++) for(unsigned dx=0;dx<4;dx++){
            unsigned x=(v.x/b+dx+period/b-1)%(period/b);
            unsigned key=((v.t/b+dt)<<16)|(x<<8)|(v.y/b);
            for(unsigned dy=0;dy<4;dy++)
                items.push_back((Word(key+dy)<<32)|(Word(i)<<6)|(dt<<4)|(dx<<2)|dy);
        }
    }
    sort(items.begin(),items.end());
    vector<unsigned> weight(hits.size()), choice(hits.size()), tags;
    vector<bool> erased(hits.size());
    auto idx=[&](unsigned i){return unsigned(items[i])>>6;};
    for(unsigned i=0;i<items.size();){
        unsigned j=i;
        tags.clear();
        while(j<items.size() && items[j]>>32==items[i]>>32){
            unsigned tag=box.lookup(hits[idx(j)],items[j]&63)>>42;
            if(tag){
                auto it=find(tags.begin(),tags.end(),tag);
                if(it==tags.end()) tags.push_back(tag);
                else { *it=tags.back();tags.pop_back(); }
            }
            ++j;
        }
        if(tags.empty()) for(unsigned k=i;k<j;k++){
            unsigned h=idx(k);
            if(j-i>weight[h]) {weight[h]=j-i;choice[h]=i+1;}
        }
        i=j;
    }
    for(unsigned i=0;i<items.size();){
        unsigned j=i;
        bool win=true;
        while(j<items.size() && items[j]>>32==items[i]>>32){
            win &= choice[idx(j)]==i+1;
            j++;
        }
        if(win) for(unsigned k=i;k<j;k++){
            unsigned h=idx(k),u=hits[h];
            erased[h]=true;
            if(oldest) oldest[h]=idx(i); // center members are sorted by input index
            Word word=box.lookup(u,items[k]&63);
            for(unsigned l=0;l<3;l++,word>>=14)
                if(word&16383) mask.at(graph[u].lap+l-1)^=word&16383;
        }
        i=j;
    }
    vector<unsigned> left;
    for(unsigned i=0;i<hits.size();i++) if(!erased[i]) left.push_back(hits[i]);
    return left;
}

void load_graph(const string& path,const Channels& ch,const Box& small,const Box& large,
                const optional<Box>& outer) {
    ifstream layout(path);
    unsigned extent;
    if(!(layout>>extent>>period>>back_bits) || period>256 || period<16 || period%2 ||
       !back_bits || back_bits>16) throw runtime_error("bad table dimensions");
    graph.reserve(extent);
    Vertex v;
    while(layout>>v.lap>>v.t>>v.x>>v.y>>v.channel>>v.box) {
        if(v.t>65532 || v.x>=period || v.y>252 || v.lap>=36 ||
           v.channel>=ch.pin.size() || v.box>=small.pin.size() || v.box>=large.pin.size() || (outer && v.box>=outer->pin.size()))
            throw runtime_error("bad vertex");
        graph.push_back(v);
    }
    if(!extent || graph.size()!=extent) throw runtime_error("unexpected geometry");
    index_of.resize(graph.size(),-1);
}

#ifndef WALK_FILTER_NO_MAIN
int main(int argc,char**argv) {
    if(argc<3 || argc>5) return 1;
    // With an explicit mode bit mask, run only the requested variants.
    const unsigned modes=argc>=4 ? stoul(argv[3]) : 127;
    if(!modes || modes>127) throw runtime_error("bad mode mask");
    const string root=argv[1];
    Channels ch(root+"/physical");
    Box small(root+"/boxes/1"), large(root+"/boxes/2");
    optional<Box> outer;
    if(argc==5){
        if(string(argv[4])!="--outer") return 1;
        outer.emplace(root+"/boxes/3");
    }
    load_graph(argv[2],ch,small,large,outer);
    unsigned k,j,n;
    while(cin>>k>>j>>n) {
        Packet actual;
        for(auto& w:actual) cin>>w;
        vector<unsigned> hits(n);
        for(auto& u:hits) if(!(cin>>u) || u>=graph.size()) throw runtime_error("bad id");
        if(!is_sorted(hits.begin(),hits.end())) throw runtime_error("unordered hits");
        for(int mode=0;mode<7;mode++){
            if(!(modes&(1u<<mode))) continue;
            Packet mask=actual;
            auto middle=physical(ch,hits,mask,mode);
            auto wide=boxes(small,1,middle,mask);
            auto left=boxes(large,2,wide,mask);
            cout<<k<<" "<<j<<" "<<mode<<" "<<n<<" "<<middle.size()<<" "<<wide.size()<<" "<<left.size();
            if(outer) {
                auto pending=boxes(*outer,4,left,mask);
                cout<<" "<<pending.size();
            }
            for(auto w:mask) cout<<" "<<w;
            cout<<"\n";
        }
    }
}
#endif
