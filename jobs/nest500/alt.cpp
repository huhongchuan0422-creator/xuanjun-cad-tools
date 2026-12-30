// Fixed-container guided overlap search. Rectangle union covers are conservative;
// alt.py independently checks all final shapes against the source polygons.
#include <bits/stdc++.h>
using namespace std;
using I=long long;
struct R{int x,y,r,t;};
struct Shape{int w,h,ang;vector<R> boxes;};
struct Item{int x=0,y=0,a=0;};
struct Event{int z; double d; bool operator<(const Event &e)const{return z<e.z;}};
int main(int argc,char **argv){
    int n,W,H,g;R obstacle;cin>>n>>W>>H>>g>>obstacle.x>>obstacle.y>>obstacle.r>>obstacle.t;
    mt19937 rng(stoul(argv[1]));
    using Clock=chrono::steady_clock;
    auto deadline=Clock::now()+chrono::seconds(stoi(argv[2]));
    vector<vector<Shape>> shape(n+1);
    vector<double> area(n);
    vector<int> order(n);iota(order.begin(),order.end(),0);
    for(int i=0;i<n;i++){
        int m;cin>>m>>area[i];
        while(m--){
            Shape s;int z;cin>>s.ang>>s.w>>s.h>>z;
            s.boxes.resize(z);
            for(auto &b:s.boxes)cin>>b.x>>b.y>>b.r>>b.t;
            if(s.w<=W&&s.h<=H)shape[i].push_back(s);
        }
        if(shape[i].empty())return 2;
    }
    shape[n].push_back({W,H,0,{obstacle}});
    vector<Item> p(n+1);
    vector<vector<double>> weight(n+1,vector<double>(n+1,1.));
    vector<int> active;
    auto pairCost=[&](int i,Item a,int j,Item b){
        auto &u=shape[i][a.a],&v=shape[j][b.a];
        if(a.x+u.w+g<=b.x||b.x+v.w+g<=a.x||a.y+u.h+g<=b.y||b.y+v.h+g<=a.y)return 0LL;
        I result=0;
        for(auto f:u.boxes)for(auto h:v.boxes){
            int dx=min(a.x+f.r,b.x+h.r)+g-max(a.x+f.x,b.x+h.x);
            int dy=min(a.y+f.t,b.y+h.t)+g-max(a.y+f.y,b.y+h.y);
            if(dx>0&&dy>0)result+=I(dx)*dy;
        }
        return result;
    };
    auto penalty=[&](int i,Item a){
        double value=0;
        for(int j:active)if(i!=j)value+=weight[i][j]*pairCost(i,a,j,p[j]);
        return value;
    };
    vector<Event> events;
    events.reserve(512);
    // Sum the exact piecewise-linear overlap areas along one axis. In a
    // plateau one may slide to either end without changing the objective.
    auto sweep=[&](int i,Item &a,bool vertical,int tie){
        auto &u=shape[i][a.a];int limit=vertical?H-u.h:W-u.w;
        events.clear();
        for(int j:active)if(i!=j){
            auto b=p[j];auto &v=shape[j][b.a];
            if(vertical?(a.x+u.w+g<=b.x||b.x+v.w+g<=a.x):(a.y+u.h+g<=b.y||b.y+v.h+g<=a.y))continue;
            for(auto f:u.boxes)for(auto k:v.boxes){
                int depth=vertical?min(a.x+f.r,b.x+k.r)+g-max(a.x+f.x,b.x+k.x)
                                  :min(a.y+f.t,b.y+k.t)+g-max(a.y+f.y,b.y+k.y);
                if(depth<=0)continue;
                int l=vertical?f.y:f.x,r=vertical?f.t:f.r;
                int L=vertical?b.y+k.y:b.x+k.x,R=vertical?b.y+k.t:b.x+k.r;
                double d=depth*weight[i][j];
                events.push_back({L-r-g,d});events.push_back({L-l,-d});
                events.push_back({R-r,-d});events.push_back({R-l+g,d});
            }
        }
        events.push_back({0,0});events.push_back({limit,0});
        sort(events.begin(),events.end());
        int pos=0,last=events[0].z;
        double val=0,slope=0,best=1e100;
        for(auto e:events){
            if(e.z>limit)break;
            val+=slope*(e.z-last);last=e.z;slope+=e.d;
            if(e.z<0)continue;
            if(val<best-.05||(val<=best+.05&&tie>0)){best=val;pos=e.z;}
        }
        (vertical?a.y:a.x)=pos;
    };
    auto legalize=[&](int i,Item &q){
        auto &u=shape[i][q.a];q.x=clamp(q.x,0,W-u.w);q.y=clamp(q.y,0,H-u.h);
    };
    auto output=[&](int attempts){
        int roof=0;
        for(int i=0;i<n;i++)roof=max(roof,p[i].y+shape[i][p[i].a].h);
        cout<<roof<<" "<<attempts<<"\n";
        for(int i=0;i<n;i++)cout<<i<<" "<<shape[i][p[i].a].ang<<" "<<p[i].x<<" "<<p[i].y<<"\n";
    };
    // Seed a nearly legal packing with low event placements, rotating
    // each part as needed. The search solver can still change every pose.
    vector<Item> incumbent;I best=LLONG_MAX;
    int starts=0;
    for(;Clock::now()<deadline;starts++){
        for(auto &row:weight)fill(row.begin(),row.end(),1.);
        active={n};
        vector<double> rank(n);
        for(int i=0;i<n;i++){
            auto &s=shape[i][0];rank[i]=(starts%3==0?area[i]:starts%3==1?max(s.w,s.h):double(s.w)*s.h)*(1+.005*(rng()%80));
        }
        sort(order.begin(),order.end(),[&](int a,int b){return rank[a]>rank[b];});
        if(starts%3==2&&!incumbent.empty()){
            p=incumbent;
            active.insert(active.end(),order.begin(),order.end());
            for(int k=0;k<2;k++){
                int i=rng()%n,j=rng()%n;
                swap(p[i].x,p[j].x);swap(p[i].y,p[j].y);
                legalize(i,p[i]);legalize(j,p[j]);
            }
        }else{
            for(int i:order){
                double mincost=1.e100;
                for(int a=0;a<int(shape[i].size());a++){
                    auto &s=shape[i][a];
                    for(int xx:{0,(W-s.w)/2,W-s.w}){
                        Item q{xx,0,a};
                        sweep(i,q,true,-1);sweep(i,q,false,-1);sweep(i,q,true,-1);
                        double score=penalty(i,q)*1000.+q.y+q.x*.08+s.h*(starts%5)*.14;
                        if(score<mincost){p[i]=q;mincost=score;}
                    }
                }
                active.push_back(i);
            }
        }
        I local=LLONG_MAX;int stale=0;
        for(int round=0;round<900&&stale<240&&Clock::now()<deadline;round++){
            shuffle(order.begin(),order.end(),rng);
            int drift=(round/4)%4;
            for(int i:order){
                Item origin=p[i],next=origin;
                double cost=penalty(i,origin);
                bool clean=cost<.5;
                if(clean&&rng()%3)continue;
                int attempts=clean?1:((round%5==4)?8:3);
                for(int z=0;z<attempts;z++){
                    Item q=origin;
                    if(z){
                        q.a=(origin.a+z)%shape[i].size();
                        auto &s=shape[i][q.a];
                        if(z>=4){q.x=rng()%(W-s.w+1);q.y=rng()%(H-s.h+1);}
                        else if(z%2){
                            auto &old=shape[i][origin.a];
                            q.x+=(old.w-s.w)/2;q.y+=(old.h-s.h)/2;
                        }
                        legalize(i,q);
                    }
                    bool vert=(rng()&1);
                    for(int pass=0;pass<3;pass++,vert=!vert)sweep(i,q,vert,(drift>>(int)vert)&1);
                    double v=penalty(i,q);
                    if(v<cost-.05||(v<=cost+.05&&(!z||rng()%4==0))){next=q;cost=v;}
                    if(v<.5)break;
                }
                p[i]=next;
            }
            I sum=0;vector<pair<int,int>> clashes;
            for(int i=0;i<n;i++)for(int j=i+1;j<=n;j++){
                I value=pairCost(i,p[i],j,p[j]);sum+=value;
                if(value>0)clashes.emplace_back(i,j);
            }
            if(!sum){output(starts+1);return 0;}
            if(sum<best){best=sum;incumbent=p;}
            if(sum<local){local=sum;stale=0;}else stale++;
            for(auto [i,j]:clashes){
                weight[i][j]+=1.5;weight[j][i]=weight[i][j];
            }
            if(stale&&stale%20==0){
                auto [i,j]=clashes[rng()%clashes.size()];
                if(j!=n&&rng()%2)swap(i,j);
                p[i].a=rng()%shape[i].size();legalize(i,p[i]);
            }
        }
    }
    cout<<H+1<<" "<<starts<<"\n";
}
