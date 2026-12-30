#include <bits/stdc++.h>
using namespace std;
struct R{int x,y,r,t;};
struct Pose{int w,h,a;vector<R> rect;};
struct Pl{int id,a,x,y;};
int main(int argc,char**argv){
 int n,W,H,G;R corner;
 cin>>n>>W>>H>>G>>corner.x>>corner.y>>corner.r>>corner.t;
 vector<vector<Pose>> p(n);
 vector<double> area(n);
 for(int i=0;i<n;i++){
   int m;cin>>m>>area[i];while(m--){
     Pose u;int z;cin>>u.a>>u.w>>u.h>>z;
     while(z--){R r;cin>>r.x>>r.y>>r.r>>r.t;u.rect.push_back(r);}
     p[i].push_back(u);
   }
 }
 mt19937 gen(stoul(argv[1]));int best=INT_MAX;
 vector<Pl> res;
 struct Entry{int peak,style; double mean;vector<int> order,force;};
 vector<Entry> elite;
 using watch=chrono::steady_clock;
 auto end=watch::now()+chrono::seconds(stoi(argv[2]));int trial=0;
 while(watch::now()<end && best>H){
    int style=trial%8; vector<int> force(n,-1);
    vector<int> order(n);iota(order.begin(),order.end(),0);
    if(trial<32||gen()%15==0){
       vector<double> val(n);
       for(int i:order){auto &u=p[i][0];val[i]=(trial%3==0?area[i]:trial%3==1?max(u.w,u.h):double(u.w)*u.h)*(1.+(gen()%50)*.01);}
       sort(order.begin(),order.end(),[&](int i,int j){return val[i]>val[j];});
    }else{
       auto &e=elite[gen()%elite.size()];
              order=e.order; force=e.force;
       if(gen()%2){
          int id=order[gen()%n];
          force[id]=gen()%(p[id].size()+1)-1;
       }
       if(gen()%8)style=e.style;
       int swaps=(gen()%4==0?0:1+gen()%(gen()%5?2:5));
       while(swaps--){
          int i=gen()%n,j=gen()%n;
          if(gen()%4==0)i=n-1-gen()%min(n,6);
          if(i>j)swap(i,j);
          if(gen()%2)swap(order[i],order[j]);
          else rotate(order.begin()+i,order.begin()+j,order.begin()+j+1);
       }
    }
    vector<R> fixed;vector<Pl> sheet;
    if(corner.r>corner.x&&corner.t>corner.y)fixed.push_back(corner);
    int height=0;double mean=0;
    for(int i:order){
       int opt=INT_MAX,bx=0,by=0,ba=0;
       for(int a=0;a<(int)p[i].size();a++){
          auto &u=p[i][a];
          if(u.w>W||(force[i]!=-1&&force[i]!=a))continue;
          vector<R> forbid;forbid.reserve(fixed.size()*u.rect.size());
          for(auto r:fixed)for(auto b:u.rect){
             R l{r.x-b.r-G,r.y-b.t-G,r.r-b.x+G,r.t-b.y+G};
             if(l.r>0&&l.x<W-u.w&&l.t>0)forbid.push_back(l);
          }
          sort(forbid.begin(),forbid.end(),[](R a,R b){return a.y<b.y;});
          int x=0;
          while(x+u.w<=W){
             int y=0,nx=W+1;
             for(auto &f:forbid){
                if(f.y>=y)break;
                if(f.t>y&&f.x<x&&x<f.r){y=f.t;nx=min(nx,f.r);}
             }
             int v=style==0?y*10:style==1?10*(y+u.h):style==2?10*y+3*u.h:style==3?10*y+x:10*max(height,y+u.h)+y;
             if(style==5)v=10*y+6*u.h;
             if(style==6)v=10*y+u.h;
             if(style==7)v=10*y+2*u.h+x;
             if(v<opt||(v==opt&&x<bx)){opt=v;bx=x;by=y;ba=a;}
             if(y==0)break;
             x=nx;
          }
       }
       if(opt==INT_MAX)return 2;
       auto &u=p[i][ba];
              long long excess=max(0,by+u.h-H);
       mean+=area[i]*(by+.5*u.h)+100.*excess*excess;
       height=max(height,by+u.h);
       sheet.push_back({i,u.a,bx,by});
       for(auto r:u.rect)fixed.push_back({r.x+bx,r.y+by,r.r+bx,r.t+by});
    }
    if(height<best){best=height;res=sheet;}
    // Admit several solutions at a plateau but suppress repeat permutations.
    if(elite.size()<26||mean<=elite.back().mean){
       if(none_of(elite.begin(),elite.end(),[&](const auto &v){
           return v.peak==height&&v.mean==mean&&v.style==style;
       })){
          elite.push_back({height,style,mean,order,force});
          sort(elite.begin(),elite.end(),[](const auto&a,const auto&b){
              return a.mean<b.mean;
          });
          if(elite.size()>26)elite.pop_back();
       }
    }
    trial++;
 }
 cout<<best<<" "<<trial<<endl;
 for(auto u:res)cout<<u.id<<" "<<u.a<<" "<<u.x<<" "<<u.y<<endl;
}

