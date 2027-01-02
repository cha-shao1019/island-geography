// 造山＋河流下切（stream power，隱式解，Braun & Willett 2013）＋臨界坡度＋坡面擴散。
// uplift z.f32 U.f32 K.f32 fixed.u8 out.f32 N cell steps Sc D
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <math.h>
typedef struct{float z;int i;}Q; static Q*h;static int hn;
static void push(float z,int i){int k=hn++;while(k){int p=(k-1)/2;if(h[p].z<=z)break;h[k]=h[p];k=p;}h[k].z=z;h[k].i=i;}
static Q pop(void){Q r=h[0],l=h[--hn];int k=0;for(;;){int c=2*k+1;if(c>=hn)break;if(c+1<hn&&h[c+1].z<h[c].z)c++;if(h[c].z>=l.z)break;h[k]=h[c];k=c;}h[k]=l;return r;}
static void rd(const char*f,void*p,size_t s){FILE*a=fopen(f,"rb");if(!a||fread(p,1,s,a)!=s){fprintf(stderr,"read %s\n",f);exit(1);}fclose(a);}
int main(int c,char**v){int N=atoi(v[6]);float cell=atof(v[7]);int T=atoi(v[8]);float Sc=atof(v[9]),D=atof(v[10]);size_t n=(size_t)N*N;
 float*z=malloc(4*n),*U=malloc(4*n),*K=malloc(4*n),*A=malloc(4*n),*t=malloc(4*n);unsigned char*F=malloc(n),*seen=malloc(n);int*rec=malloc(4*n),*ord=malloc(4*n);float*rl=malloc(4*n);h=malloc(sizeof(Q)*(n+8));
 rd(v[1],z,4*n);rd(v[2],U,4*n);rd(v[3],K,4*n);rd(v[4],F,n);
 int dx[8]={1,-1,0,0,1,1,-1,-1},dy[8]={0,0,1,-1,1,-1,1,-1};
 for(int s=0;s<T;s++){memset(seen,0,n);hn=0;int m=0;
  for(size_t i=0;i<n;i++)if(F[i]){seen[i]=1;rec[i]=i;int x=i%N,y=i/N,e=0;for(int q=0;q<4;q++){int a=x+dx[q],b=y+dy[q];if(a>=0&&b>=0&&a<N&&b<N&&!F[b*N+a])e=1;}if(e)push(z[i],i);}
  // 由低往高淹沒：得到每格的下游格（不會有窪地）與處理順序
  while(hn){Q q=pop();int i=q.i,x=i%N,y=i/N;if(!F[i])ord[m++]=i;
   for(int k=0;k<8;k++){int a=x+dx[k],b=y+dy[k];if(a<0||b<0||a>=N||b>=N)continue;int j=b*N+a;if(seen[j])continue;seen[j]=1;rec[j]=i;rl[j]=(k<4?1.f:1.41421f)*cell;if(z[j]<q.z+1e-4f)z[j]=q.z+1e-4f;push(z[j],j);}}
  // 改挑最陡的已處理鄰格當下游，水系比較自然
  for(size_t i=0;i<n;i++)A[i]=cell*cell;
  for(int k=0;k<m;k++){int i=ord[k],x=i%N,y=i/N;float best=(z[i]-z[rec[i]])/rl[i];for(int q=0;q<8;q++){int a=x+dx[q],b=y+dy[q];if(a<0||b<0||a>=N||b>=N)continue;int j=b*N+a;float l=(q<4?1.f:1.41421f)*cell,g=(z[i]-z[j])/l;if(g>best){best=g;rec[i]=j;rl[i]=l;}}}
  for(int k=m-1;k>=0;k--)A[rec[ord[k]]]+=A[ord[k]];
  for(int k=0;k<m;k++){int i=ord[k],r=rec[i];float f=K[i]*powf(A[i],.45f)/rl[i];float nz=(z[i]+U[i]+f*z[r])/(1+f);float cap=z[r]+Sc*(.82f+.36f*(float)((i*2654435761u>>20)&1023)/1023.f)*rl[i];if(nz>cap)nz=cap;z[i]=nz;}
  for(int r=0;r<2;r++){memcpy(t,z,4*n);for(int y=1;y<N-1;y++)for(int x=1;x<N-1;x++){int i=y*N+x;if(!F[i])z[i]=t[i]+D*(t[i-1]+t[i+1]+t[i-N]+t[i+N]-4*t[i]);}}
 }
 if(c>11){FILE*q=fopen(v[11],"wb");fwrite(A,4,n,q);fclose(q);}
 FILE*o=fopen(v[5],"wb");fwrite(z,4,n,o);fclose(o);return 0;}
