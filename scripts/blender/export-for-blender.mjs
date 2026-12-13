import {colorAt,slopeAt,HALF,SZ} from '../../lib/terrain/terrain.js';
import {readFileSync,writeFileSync,mkdirSync} from 'node:fs';
const N=480,n1=N+1,q=new Int16Array(readFileSync(new URL('../../public/terrain/heights-480.bin', import.meta.url)).buffer.slice(0));
const H=new Float32Array(q.length);for(let i=0;i<q.length;i++)H[i]=q[i]/100;
const W={H,n1,N};const out=Buffer.alloc(n1*n1*3);
for(let j=0;j<n1;j++)for(let i=0;i<n1;i++){const x=-HALF+SZ*i/N,z=-HALF+SZ*j/N,k=j*n1+i,c=colorAt(x,z,H[k],slopeAt(W,x,z));for(let t=0;t<3;t++)out[k*3+t]=Math.round(Math.min(1,Math.max(0,c[t]))*255)}
mkdirSync('out-blender',{recursive:true});
writeFileSync('out-blender/colors-480.bin',out);
writeFileSync('out-blender/heights-480.bin',Buffer.from(q.buffer));
console.log('ok',out.length,q.length);
