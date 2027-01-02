// Isolate the animated layers and camera from the page's controls.
;(()=>{
const {buildSet,animateSet}=(()=>{
// Art directions are expressed on the 1672 x 941 original cels. No lettering
// occurs in a movable piece. The same rig is projected into both viewfinders.
const sin=Math.sin,cos=Math.cos,sqrt=Math.sqrt
const sat=x=>Math.max(0,Math.min(1,x))
const smooth=x=>(x=sat(x),x*x*(3-2*x))
function sheet(w,h){const c=document.createElement('canvas');c.width=w;c.height=h;return c}
const sea=[
'M743 629H1230L1214 658L1154 666L1120 703L1053 691L1011 721L944 710L871 722L773 701L694 719Z',
'M71 156H334V139H471L293 225L147 229Z M601 199Q660 138 769 207L747 251L690 280L610 249Z',
'M1347 425H1672V490L1578 506L1458 506L1458 469L1417 471L1412 501L1388 504L1384 483L1330 499Z',
'M319 408L519 398L496 371L660 373L642 422L568 450L568 469L467 512L411 502L414 466Z',
'M0 474H159L139 494L442 510L463 527L731 529L720 613L688 626L669 708L388 729L325 731L236 734L168 747L0 784Z',
'M1045 466L1672 456V549L1511 567L1449 570L1414 539L1355 569L1201 551L1164 500L1109 483L1033 504Z',
'M894 528H1102L1087 541L1043 569L994 582L918 566Z',
'M405 387L834 394L795 467L703 489L606 511L551 546L542 571L423 569L421 539L393 511L348 504Z',
'M1103 371L1672 359V509H1645L1612 410H1525L1491 435L1371 475L1306 425L1225 444L1185 421L1107 408Z',
'M703 631L1243 638L1202 659L1145 687L1044 674L976 725L853 718L779 696L703 724Z']
const sky=[
'M413 0H802L831 136L857 222L1107 279L1304 302L1660 279V524L1446 564L1268 554L735 569L749 512L787 490L782 374L697 352L613 266L551 236L420 134Z',
'M268 0H415L446 78L483 112L414 130H337L271 106L173 93Z',
'M1173 246L1315 210L1363 149L1400 191L1544 280L1671 280V368H1215L1186 307Z',
'M314 276L671 132L698 259L643 324L451 320Z M308 223L431 130L582 135L520 165Z',
'M0 42L757 47L748 305L691 305L680 192L619 182L587 338L400 369L169 392L0 427Z',
'M1148 336L1226 310L1257 205L1369 139L1463 166L1488 232L1462 272L1536 340L1668 334V398L1435 401L1135 361Z',
'M1111 192L1195 147L1215 89L1389 68L1454 167L1350 267L1232 381L1075 345Z',
'M362 249L524 173L578 93L764 72L859 125L824 261L576 308L410 319Z',
'M980 162L1227 70L1463 33L1650 99L1669 260L1267 274L1116 277L912 253Z',
'M434 0H1043L1212 177L1429 195L1507 270L1672 302V488L1485 523L1132 529L754 561L711 492L709 346L650 276L571 172L402 121Z']
const flicker=[
'M893 899L1119 860L1470 784L1672 770V941H968Z',
'M889 65L1672 0V429L1489 407L1357 148L935 114Z M54 435L167 395L201 646L216 883L0 936V507Z M279 367L441 310L556 513L415 451Z M543 390L663 367L665 468L495 506Z',
'M316 0H478L591 179L757 441L771 529L605 443L464 275Z M83 0H269L191 113L85 71Z',
'M1317 147L1672 123V834L1431 820L1544 410L1452 293Z M358 776L712 816L687 889L388 915Z',
'M938 20L1291 0L1048 98L916 191Z M1468 0H1672L1670 345L1504 224Z M819 829L1601 730L1659 916L1035 886Z',
'M175 3L670 0L764 488L625 384L565 152L175 87Z M24 905L542 800L605 930H5Z M840 901L1611 868V941H752Z',
'M283 48L739 197L725 495L591 222L288 119Z M900 783L1110 727L1222 810L993 930L830 930Z',
'M1314 69L1573 39L1637 280L1434 287L1343 150Z M1060 810L1459 695L1562 809L1238 819Z M3 725L91 691L150 851L39 813Z',
'M4 16L452 0L551 167L657 366L632 419L447 150L191 81Z M497 857L759 798L846 879L522 924Z',
'M901 923L1138 866L1604 829L1668 924L1221 939Z']
function region(i){
 const c=sheet(836,471),g=c.getContext('2d')
 g.fillStyle='#000';g.fillRect(0,0,c.width,c.height)
 g.scale(.5,.5);g.globalCompositeOperation='lighter'
 function paint(path,color,blur){
   g.filter='blur('+blur+'px)';g.fillStyle=color;g.fill(new Path2D(path))
 }
 paint(sea[i],'#ff0000',2)
 paint(sky[i],'#00ff00',12)
 paint(flicker[i],'#0000ff',13)
 return c
}
// Mounting points, reach and torsional flexibility of individual sprigs.
// Each part uses the original painted colours. A coverage matte cuts out
// only leaves and stems inside the hand-selected outline.
const trees=[
[[1127,0,1208,73,1194,2,1.26],[1212,0,1406,142,1379,8,.85],[1470,71,1671,253,1665,77,.91]],
[[0,20,118,145,22,27,1.1],[420,0,504,57,497,1,1.22],[684,0,784,108,723,3,.83],[822,21,940,161,851,23,.84],[998,10,1149,104,1045,16,1.14]],
[[1167,48,1352,202,1339,47,.81],[1481,99,1637,266,1521,105,.93],[1390,82,1485,200,1431,84,1.08]],
[[245,54,393,174,306,64,.99],[407,0,642,101,479,6,.75],[124,264,257,350,164,267,.81],[1430,89,1545,186,1524,94,1]],
[],
[[1251,65,1367,156,1357,67,.93],[1465,188,1579,328,1571,206,.85],[1570,159,1671,309,1651,172,.92],[1377,35,1478,151,1422,40,1]],
[[1113,0,1287,111,1151,14,.91],[952,177,1095,280,981,188,1.14],[969,54,1066,169,1011,58,.82]],
[[80,195,202,364,106,230,.77,1],[335,71,507,193,364,101,.89,1],[447,0,602,79,509,5,.89,1],[196,149,319,272,222,162,.96,1]],
[[938,0,1086,114,1031,2,.95],[806,207,923,321,813,260,1.05],[790,8,914,146,819,18,.77]],
[[1125,0,1209,73,1191,0,1.3],[1213,0,1417,135,1395,4,.84],[1471,73,1671,249,1665,79,.94]]]
const parts=[
[[1138,590,1387,849,1142,843,1,'page','M1141 844 C1187 757 1210 674 1258 650 C1288 631 1340 613 1383 597 C1368 610 1356 634 1347 674 Q1343 693 1325 702 Q1218 752 1141 844Z'],
 [1138,679,1435,849,1142,843,.84,'leaf2','M1141 844 C1209 746 1306 660 1433 701 Q1379 711 1356 778 C1292 749 1157 799 1141 844Z']],
[],
[[930,196,1156,315,1041,258,1,'slip','M934 295 Q1032 247 1080 201 Q1112 227 1152 221 Q1082 313 1004 312 Q972 296 934 295Z'],
 [583,620,978,840,968,624,.85,'ribbon','M587 836 C670 686 734 752 791 715 C849 671 859 644 921 634 L973 623 C885 760 838 705 789 745 C748 796 691 743 587 836Z']],
[],[],
[[1066,25,1197,266,1135,25,1,'bell','M1131 25L1138 25L1138 88Q1146 93 1138 102 C1180 103 1210 144 1176 182 Q1171 196 1132 197 L1127 222 L1110 262L1104 261L1120 218L1123 197 Q1084 196 1084 183 C1056 148 1085 103 1129 102Q1122 92 1131 89Z'],
 [944,250,1142,417,1107,259,1,'tail','M1085 257Q1108 260 1135 257 C1096 345 1083 360 1029 411 Q996 392 946 386 C1019 352 1048 328 1085 257Z'],
 [1286,603,1444,753,1302,690,1,'news','M1295 689 C1344 657 1343 647 1439 611 C1401 758 1389 685 1362 752 L1292 728Z']],
[],[[281,594,297,672,289,601,1,'coffee','M283 600 H295V665H283Z']],
[[767,613,828,748,807,616,1,'mark','M806 612L826 614Q803 617 802 690Q803 719 791 743L785 731L767 743Q784 714 784 682Q786 621 806 612Z']],[]]
// Transparent cel plus the narrow strip behind its moving edge. Generate once
// locally when loading the art. No remote requests, per-frame readback or filters.
function piece(art,p){
 const [x,y,X,Y,hx,hy,gain,type,path]=p,w=X-x,h=Y-y
 const matte=sheet(w,h),g=matte.getContext('2d',{willReadFrequently:true})
 g.drawImage(art,x,y,w,h,0,0,w,h)
 let colors=g.getImageData(0,0,w,h),src=colors.data
 let mask=new Uint8Array(w*h),b=sheet(w,h),bg=b.getContext('2d'),plate=bg.createImageData(w,h)
 if(path){
   g.clearRect(0,0,w,h);g.save();g.translate(-x,-y);g.fill(new Path2D(path));g.restore()
   const a=g.getImageData(0,0,w,h).data
   for(let j=0;j<w*h;j++){
     let r=src[j*4],gg=src[j*4+1],bl=src[j*4+2]
     mask[j]=a[j*4+3]
     if(type==='ribbon')mask[j]=sat((r-gg-38)*.066)*sat((r-bl-31)*.045)*255
     if(type==='mark')mask[j]=a[j*4+3]/255*sat((r-gg-75)*.05)*sat((r-bl-87)*.05)*255
     if(type==='tail')mask[j]=a[j*4+3]*sat((gg-bl+3)*.12)*sat((gg-149)/27)
     if((type==='page'||type==='leaf2')&&y+Math.floor(j/w)<739){
       mask[j]*=sat((r-160)/30)*sat((r-gg+8)/10)
     }
     if(type==='bell'&&(j/w<78||j/w>171))mask[j]*=1-sat((bl-gg-25)*.09)*sat((105-r)*.1)
     if(type==='coffee')mask[j]=sat((r-bl-49)*.09)*255
   }
 }else{
   for(let j=0;j<w*h;j++){
    const r=src[j*4],m=src[j*4+1],v=src[j*4+2]
    let k=sat((m-v-10)*.094)*sat((m-r+53)*.061)
    if(type===1)k=Math.max(k,sat((r-m-31)*.066)*sat((v-m-3)*.082))
    mask[j]=k*255
   }
 }
 // Grow the occlusion by two pixels on large objects so a pale paper
 // rim cannot be copied into the newly visible patch of blue sky.
 const thick=path&&type!=='ribbon'&&type!=='coffee'

 // Nearest visible background is propagated only into the covered area.
 const owner=new Int32Array(w*h),queue=new Int32Array(w*h),fill=new Uint8Array(w*h)
 let end=0
 for(let j=0;j<w*h;j++){
   const opaque=mask[j]>40
   let p=opaque?255:0
   if(!p&&(mask[j-1]>76||mask[j+1]>76||mask[j-w]>76||mask[j+w]>76))p=thick?255:201
   if(!p&&thick&&(mask[j-2]>76||mask[j+2]>76||mask[j-w*2]>76||mask[j+w*2]>76))p=243
   if(!p){owner[j]=j+1;queue[end++]=j}
   else fill[j]=p
 }
 let start=0
 function pass(next,prev){
   if(!owner[next]){owner[next]=owner[prev];queue[end++]=next}
 }
 while(start<end){
   const j=queue[start++]
   if(j%w)pass(j-1,j)
   if(j%w<w-1)pass(j+1,j)
   if(j>=w)pass(j-w,j)
   if(j<w*(h-1))pass(j+w,j)
 }
 for(let j=0;j<w*h;j++){
    const n=(owner[j]-1)*4,k=j*4
    if(!fill[j]){plate.data[k]=src[k];plate.data[k+1]=src[k+1];plate.data[k+2]=src[k+2]}
    if(fill[j]){
     plate.data[k]=src[n];plate.data[k+1]=src[n+1];plate.data[k+2]=src[n+2];plate.data[k+3]=fill[j]
    }
    src[k+3]=mask[j]
 }
 if(thick){
   const pixels=plate.data, width=w*4
   // Continue vertical features behind the hanging tag and loose note.
   // Diffuse only hidden colours, never soften the edge of the painting.
   for(let j=0;j<w*h;j++){
     if(!fill[j])continue
     const X=x+j%w,Y=y+Math.floor(j/w),k=j*4
     if(type==='tail'){
       // Keep a continuous timber stile behind the tail, with the deep
       // blue grading to a much paler haze towards the water.
       const skyA=((337+(X+Y)%12-y)*w+994+(X%10)-x)*4, skyB=((405+(X+Y)%11-y)*w+986+(X%9)-x)*4
       const wood=((263+Y%15-y)*w+X-x)*4
       const side=((Y-y)*w+1137-x)*4
       const mix=smooth((X-979)/7),haze=sat((Y-343)/62),lit=smooth((X-1052)/73)
       for(let n=0;n<3;n++){
         const blue=src[skyA+n]*(1-haze)+src[skyB+n]*haze
         const above=((Math.min(348,Y)-y)*w+996+(X%10)-x)*4
         const match=smooth((Y-324)/26)
         const value=(src[above+n]*(1-match)+blue*match)*(1-lit)+lit*src[side+n]
         pixels[k+n]=(1-mix)*src[wood+n]+mix*value
       }
     }
     if((type==='leaf2'&&X<Math.min(1385,1385-(Y-714)*.65))||(type==='page'&&Y>710&&X<1232)){
       for(let n=0;n<3;n++)pixels[k+n]=src[k+n]
     }
     if(type==='slip'){
       const z=(j%w+(Y<238?2:h-2)*w)*4
       for(let n=0;n<3;n++)pixels[k+n]=src[z+n]
     }
   }
   let scratch=new Uint8ClampedArray(pixels.length)
   for(let step=0;step<10;step++){
     const a=step%2?scratch:pixels,b=step%2?pixels:scratch
     if(!step)b.set(a)
     for(let j=w+1;j<w*h-w-1;j++){
       if(!fill[j])continue
       for(let k=j*4;k<j*4+3;k++){
         b[k]=(a[k-4]+a[k+4]+a[k-width]+a[k+width]+2*a[k])/6
       }
     }
   }
 }
 g.putImageData(colors,0,0);bg.putImageData(plate,0,0)
 return {x,y,hx,hy,w,h,gain,mode:path?type:'twig',matte,b}
}
function buildSet(i,art){
 const props=[...trees[i],...parts[i]].map(p=>piece(art,p))
 const images=props.flatMap(p=>[p.matte,p.b])
 return {i,images,art,map:region(i),props}
}


// The field is sampled retrospectively at a world position, not under the
// current screen cursor. A quick flick past a prop makes a short-lived eddy.
function draught(x,y,r,puffs,lag=.091){
 let peak=0,force=0
 for(let j=puffs.length-1;j>=0;j--){
   const [a,b,age,v]=puffs[j]
   const q=((x-a)**2+(y-b)**2)/r**2
   if(q>1)continue
   const t=Math.max(0,age-lag),strength=smooth(1-q)*v*smooth(age/lag)*Math.exp(-t*4.45)
   if(strength>peak){peak=strength;force=strength*cos(6*t)}
 }
 return force
}
function animateSet(g,scene,cloud,t,to,history,still,port,d){
 const {i,props}=scene,{use,cell}=g
 if(still||!props.length)return
 const point=(x,y,u,v,brightness=1,alpha=1)=>[...to(x,y),u,v,alpha,brightness]
 function quad(tex,x,y,w,h,a=1,u=0,v=0,du=1,dv=1){
   use(tex)
   cell(point(x,y,u,v,1,a),point(x+w,y,u+du,v,1,a),
        point(x+w,y+h,u+du,v+dv,1,a),point(x,y+h,u,v+dv,1,a))
 }
 // A light sea breeze is shared across the set. High frequencies have
 // much less energy; the phase of a leaf depends on its distance upwind.
 const tide=sin(t*1.15+i*.37)*.66+sin(.634*t+i)*.34
 const breeze=(x,y)=>.47*tide+.37*sin(2.4*t-x*.006-y*.004)+.16*sin(4.19*t-x*.009+y*.003)
 let pieces=props.filter(p=>{
   let a=to(p.x-32,p.y-38),b=to(p.x+p.w+32,p.y+p.h+38)
   return b[0]>0&&a[0]<1&&b[1]>-.07&&a[1]<1.08
 })
 for(const p of pieces)quad(p.b,p.x,p.y,p.w,p.h)
 const trail=(x,y,r,delay)=>draught(x,y,r,history,delay)
 const swing=.018*sin(2.36*t+.2)+.014*tide+.006*sin(t*3.31)+.05*trail(1133,168,338,.155)
 const rx=1135-28*cos(swing)-234*sin(swing),ry=25+234*cos(swing)-28*sin(swing)
 for(const p of pieces){
   const {x,y,hx,hy,w,h,gain,mode}=p
   if(mode==='coffee'){
     const fall=(t*.67+.16)%1, z=smooth(fall/.12),len=13+4*fall
     quad(p.matte,x,594+72*fall**2,w,len,z*(1-smooth((fall-.89)/.11)),0,0,1,20/h)
     continue
   }
   const reach=mode==='twig'?221:mode==='page'||mode==='leaf2'?385:298
   const front=trail(x+w*.53,y+h*.5,reach)
   const local=breeze(hx,hy)
   const gust=local+1.79*front
   const twirl=.041*gain*(.68*gust+.32*sin(t*3.07+x*.026))
   const ring=mode==='bell'?swing:mode==='tail'?.084*sin(t*2.36+.85)+.058*tide+.041*sin(t*3.24+.88)+.17*trail(1052,302,358,.082):mode==='slip'?.042*gust:0
   const c=cos(ring),s=sin(ring)
   const lift=(.52+.35*tide+.13*sin(2.096*t+(mode==='page'?0:.94))+front*.83)*gain
   const rigid=g.soft||mode==='bell',columns=rigid?1:mode==='ribbon'?23:10, rows=rigid?1:mode==='ribbon'?6:10
   function vertex(u,v){
      const X=x+w*u,Y=y+h*v,dx=X-hx,dy=Y-hy
      let px=X,py=Y,b=1
      if(mode==='twig'){
         // The stem is fixed. Flexible lateral shoots have less inertia.
         const edge=g.soft?.36:smooth(Math.min(u,1-u,v,1-v)*5.55)
         const span=smooth(Math.hypot(dx,dy)*.0082)
         const r=(twirl+.012*span*sin(t*4.24+X*.038-Y*.024))*edge
         px=hx+dx*cos(r)-dy*sin(r)+edge*gust*span*2.0
         py=hy+dy*cos(r)+dx*sin(r)-edge*span*.84*local
         b+=edge*span*(.028*local+.017*sin(t*2.01-u*4.18))
      }else if(mode==='bell'||mode==='tail'||mode==='slip'){
         const tail=mode==='tail',loose=mode==='slip'
         px=(tail?rx:hx)+dx*c-dy*s
         py=(tail?ry:hy)+dy*c+dx*s
         if(tail){
           // A hanging strip curves about the rotated end of the clapper.
           const r=.33*sin(t*2.63-3.4*v)+.15*gust
           const z=dy*(1-cos(r))*v
           px+=sin(4.22*t-4.7*v)*v*3.7+z*.84
           py-=z*.59+v*(u-.5)*sin(t*3.26)*5
           b+=v*(r*.099+.033*sin(t*3.26-7*v))
         }else if(loose){
           px+=sin(1.15*t+.69)*4.7+front*6
           py-=8.9*tide+front*15+u*u*sin(t*3.166)*3.08
           b+=.02*gust
         }else b+=s*.25
      }else if(mode==='page'||mode==='leaf2'||mode==='news'){
         // Develop a thin sheet around a rising, curved fore-edge.
         // Arc length stays constant. Softly change the reflected skylight.
         const run=Math.max(0,dx*.808-dy*.588)
         const reach=mode==='news'?145:mode==='leaf2'?278:324
         const theta=run/reach*lift*(mode==='news'?.163:.133)
         const pulled=run*(theta?1-Math.sin(theta)/theta:0)
         const z=run*(1-cos(theta))/(theta||1)
         const ripple=sin(t*3.48+v*2.76+u*1.28)*u*u*1.24
         px-=.81*pulled+.22*z
         py+=.59*pulled-.65*z+ripple
         b+=.27*theta-.055*sin(3.68*run/reach)*lift
      }else if(mode==='ribbon'||mode==='mark'){
         const bookmark=mode==='mark',r=bookmark?v:1-u
         const phase=t*2.94-6.48*r
         const curl=(.26*sin(phase)+.10*gust)*r
         const z=(1-cos(curl))*r
         px-=(bookmark?4:3.26)*r*gust+sin(phase)*1.7*r
         py-=(bookmark?75:129)*z+r*(bookmark?1:5.37)*(sin(phase)+.66*gust)
         b+=.17*curl
      }
      return point(px,py,u,v,b)
   }
   use(p.matte)
   let last=[]
   for(let k=0;k<=rows;k++){
      let row=[]
      for(let n=0;n<=columns;n++){
         row[n]=vertex(n/columns,k/rows)
         if(k&&n)cell(last[n-1],last[n],row[n],row[n-1])
      }
      last=row
   }
 }
}


return {buildSet,animateSet}
})()
// One orthographic shot. The land, cloud banks and folios occupy different
// depths. Pixels in the paper painting remain in their own original coordinates.

const sin=Math.sin,cos=Math.cos,pi=Math.PI
const clamp=x=>Math.max(0,Math.min(1,x)), ease=x=>(x=clamp(x),x*x*(3-2*x))
const vertex=`#version 300 es
precision highp float;
layout(location=0) in vec2 at;
layout(location=1) in vec2 coord;
layout(location=2) in vec4 ink;
out vec2 uv;
out vec4 tint;
void main(){
 gl_Position=vec4(at.x*2.-1.,1.-at.y*2.,0.,1.);
 uv=coord;
 tint=ink;
}`
const fragment=`#version 300 es
precision highp float;
in vec2 uv;
in vec4 tint;
uniform sampler2D art;
uniform sampler2D map;
uniform int kind;
uniform vec4 sun;
uniform vec4 wind;
out vec4 pixels;
float hash(vec2 n){
 vec3 p=fract(n.xyx*.1031);
 p+=dot(p,p.yzx+33.33);
 return fract((p.x+p.y)*p.z);
}
// Specular needles on different wave slopes. Bright glints travel and fall
// away as a wavelet turns. Dusk stretches them along the sun's reflection.
float glint(vec2 p,float t,float k,float swell){
 vec2 m=p*vec2(.10,.345)*k;
 m.x+=sin(t*1.41+floor(m.y)*.43)*.257;
 vec2 xy=floor(m);
 float j=hash(xy);
 float a=sin(t*(1.97+j*1.42)+j*62.8+xy.y*.03);
 vec2 u=fract(m)-vec2(.5+.083*a,.5+.214*sin(t*1.78+j*91.));
 float shape=max(0.,1.-dot(u*u,vec2(4.4,12.8)));
 return shape*shape*smoothstep(.66-swell,.999,a)*smoothstep(.62,1.,j);
}
void main(){
 vec4 c=texture(art,uv);
 if(kind!=0){
   float t=sun.x;
   vec2 px=uv*vec2(1672.,941.);
   vec3 m=vec3(0.);
   if(kind==1)m=texture(map,uv).rgb;
   else{
     px=uv*vec2(822.,1914.);
     m.r=smoothstep(.18,.37,c.b-c.r)*smoothstep(.032,.15,c.b-c.g);
   }
   if(m.g>.001){
     // Trade winds carry the distant sky as a separate plane. The matte
     // excludes the ink, window, leaves, lighthouse and shoreline.
     vec2 v=uv-vec2(sun.z*.0005981,-sun.z*.000031);
     vec3 drifting=texture(art,v).rgb;
     c.rgb=mix(c.rgb,drifting,m.g);
   }
   if(m.r>.001){
     vec2 r=(px-wind.xy)*vec2(.0049,.0076);
     float wake=(1.-smoothstep(.06,1.3,length(r)))*wind.z;
     float lift=.5+.5*sin(px.y*.186+px.x*.019-t*2.2+sin(px.x*.026+t)*.96);
     float sunset=sun.y*max(0.,1.-abs(px.x-1004.)*.007);
     float ref=glint(px,t,.76,wake*.22)+glint(px+10.,t*.72,1.83,.21);
     float wave=(lift-.5)*.063+ref*(1.+wake*.4+sunset*.5);
     float crest=smoothstep(.57,.855,c.r)*.187;
     c.rgb+=m.r*(wave*vec3(1.,.87,.61)+vec3(.96,.87,.78)*crest*(lift-.59));
   }
   if(m.b>.01){
     float d=sin(px.y*.024+sin(.019*px.x+1.47*t)*.65+sin(.022*px.y+1.21*t)+.011*px.x);
     c.rgb+=m.b*(.52-c.b*.27)*vec3(.07,.069,.038)*(d+.45*cos(px.x*.047+t*1.35));
   }
   if(kind==2)c.rgb=mix(c.rgb,c.rgb*vec3(1.094,.781,.76)+vec3(.172,.01,.052),sun.w);
 }
 pixels=vec4(c.rgb*tint.rgb,c.a)*tint.a;
}`
function graphics(canvas){
 let gl=canvas.getContext('webgl2',{alpha:false,depth:false,stencil:false,antialias:false,premultipliedAlpha:true,powerPreference:'low-power'})
 if(!gl)return null
 const program=gl.createProgram()
 for(const [typ,s] of [[gl.VERTEX_SHADER,vertex],[gl.FRAGMENT_SHADER,fragment]]){
   const q=gl.createShader(typ)
   gl.shaderSource(q,s);gl.compileShader(q)
   if(!gl.getShaderParameter(q,gl.COMPILE_STATUS))throw Error(gl.getShaderInfoLog(q))
   gl.attachShader(program,q)
 }
 gl.linkProgram(program);if(!gl.getProgramParameter(program,gl.LINK_STATUS))throw Error(gl.getProgramInfoLog(program))
 gl.useProgram(program)
 gl.disable(gl.DEPTH_TEST);gl.enable(gl.BLEND)
 gl.blendFunc(gl.ONE,gl.ONE_MINUS_SRC_ALPHA)
 let loc=k=>gl.getUniformLocation(program,k)
 const sky=loc('sun'),puff=loc('wind'),kind=loc('kind')
 gl.uniform1i(loc('art'),0);gl.uniform1i(loc('map'),1)
 gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL,true)
 const textures=new Map()
 const data=new Float32Array(8*16384),vbo=gl.createBuffer()
 gl.bindBuffer(gl.ARRAY_BUFFER,vbo);gl.bufferData(gl.ARRAY_BUFFER,data.byteLength,gl.DYNAMIC_DRAW)
 for(let j=0;j<3;j++){
   gl.enableVertexAttribArray(j)
   gl.vertexAttribPointer(j,j===2?4:2,gl.FLOAT,false,32,j*8)
 }
 let offset=0,texture=null,mode=0
 function tex(image){
   let obj=textures.get(image)
   if(obj)return obj
   obj=gl.createTexture()
   gl.bindTexture(gl.TEXTURE_2D,obj)
   gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.CLAMP_TO_EDGE)
   gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE)
   gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR)
   gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR)
   gl.texImage2D(gl.TEXTURE_2D,0,gl.RGBA,gl.RGBA,gl.UNSIGNED_BYTE,image)
   textures.set(image,obj)
   return obj
 }
 function flush(){
   if(!offset)return
   gl.uniform1i(kind,mode)
   gl.activeTexture(gl.TEXTURE0);gl.bindTexture(gl.TEXTURE_2D,tex(texture))
   gl.bufferSubData(gl.ARRAY_BUFFER,0,data,0,offset)
   gl.drawArrays(gl.TRIANGLES,0,offset/8)
   offset=0
 }
 function use(im,k=0){if(texture!==im||mode!==k||offset>data.length-10000){flush();texture=im;mode=k}}
 function v(x,y,u,v,a=1,r=1,g=r,b=r){
   const j=offset
   data[j]=x;data[j+1]=y;data[j+2]=u;data[j+3]=v
   data[j+4]=r;data[j+5]=g;data[j+6]=b;data[j+7]=a
   offset+=8
 }
 function cell(a,b,c,d){if(offset>data.length-48)flush();v(...a);v(...b);v(...c);v(...a);v(...c);v(...d)}
 function tint(t,late,shift,dusk,x,y,vel,mask){
   flush()
   gl.activeTexture(gl.TEXTURE1);gl.bindTexture(gl.TEXTURE_2D,tex(mask))
   gl.uniform4f(sky,t,late,shift,dusk)
   gl.uniform4f(puff,x,y,vel,0)
 }
 return {use,v,flush,tint,cell,tex,
   resize(w,h){canvas.width=w;canvas.height=h;gl.viewport(0,0,w,h)},
   get size(){return textures.size}
 }
}
const stations=[.098,.157,.218,.305,.399,.514,.64,.756,.88]
const bend=[-.079,.095,-.064,.071,.086,-.087,-.067,.074,-.064]
const folds=[.113,-.081,.061,-.033,-.082,.056,.087,-.089,.065]
const focal=[.713,.275,.731,.28,.232,.73,.73,.276,.69,.632]
const steer=[.4,.613,.432,.671,.336,.683,.318,.607,.314]
const state=(f,c=.25)=>{
 const m=Math.min(f,1-f)
 const d=(m<c?m*m/(2*c):m-c*.5)/(1-c)
 return f>.5?1-d:d
}
// Each station in this shot has its own physical depth and camera target.
// The near frame tilts and travels farther than the distant harbour.
function framing(i,enter,u,port,plane){
 const k=enter?i+1:i
 const d=enter?1-u:u, sign=enter?1:-1
 const scale=1+(port?.091:.193)*ease(d*1.87)
 const x=port?.5+(.5-plane[0])*.38:focal[k]+(plane[0]-.5)*.17
 const drift=(port?.01:.038)*sin(k*3.5+2)*ease(d*1.65)
 const left=Math.min(0,Math.max(1-scale,-(scale-1)*x+drift))
 const tilt=(port?.49:1)*(enter?folds[i]:bend[i])*ease(d*2.31)*1.64
 const travel=(port?(enter?1.64:1.252):1.96)*Math.max(0,d-.021)*1.047*ease((d-.021)/.094)
 const y=travel*sign+(enter?0:1-scale)
 const near=port&&!enter?ease(d/.39):0
 return {i:k,d,enter,scale,left,tilt,y,
   point(x,v){return [left+scale*x,y+scale*v+tilt*(x-.5)]},
   leaf(x,v){
     return [left+x*scale+(x-.5)*near*.184+near*.066*sin(k*2.41+.61),
       (enter?y:near*.648)+scale*v+(enter?tilt:near*.087*sin(k*1.78+.78))*(x-.5)]
   },
   screen(x,v){const u=(x-left)/scale;return [u,(v-y-tilt*(u-.5))/scale]}}
}
window.mountCoast=(canvas,raw,bay,cloud,frames,software=false)=>{
 let g
 try{g=software?softGraphics(canvas):graphics(canvas)}catch(e){console.error(e);return null}
 if(!g)return null
 const {cell,use,tint,flush}=g,atlas=[]
 let port=false,lastT=0
 const full=(im,a,b,c,d,k=0)=>{use(im,k);cell(a,b,c,d)}
 function prepare(i){
   if(atlas[i])return atlas[i]
   const scene=buildSet(i,raw[i])
   atlas[i]=scene
   g.tex(scene.map);g.tex(raw[i])
   for(const im of scene.images)g.tex(im)
   return scene
 }
 // A small, bounded puff follows the actual path through the scene, with
 // different attack times at cloth, paper, glass and branch. Always reversible.
 function locator(k,pose){
    const [sx,sy,sw,,,,cut]=frames[k]
    const y0=Math.min(sy,941-sw*(cut+27)/900)
    const ux=port?sw:1672,uy=port?sw*16/9:941
    return {to:(x,y)=>pose.point((x-(port?sx:0))/ux,(y-(port?y0:0))/uy),
      from:(x,y)=>{const [u,v]=pose.screen(x,y);return [u*ux+(port?sx:0),v*uy+(port?y0:0)]},
      box:[port?sx:0,port?y0:0,ux,uy]}
 }
 function paper(i,o){
   if(!port)return
   const [,,,left,mid,span,cut]=frames[i],offset=cut-22,rise=span/900*(1600-offset)
   const uv=(x,y)=>[(left+x*span)/1672,(mid-rise*.5+span/900*(y-offset))/941]
   use(raw[i])
   if(g.soft){
     const p=(x,y)=>[...o.leaf(x,y/1600),...uv(x,y)]
     cell(p(0,cut),p(1,cut),p(1,1600),p(0,1600))
     return
   }
   function row(x){
    const u=900*x
    const y=cut+10*sin(.0075*u+i*2)+2*sin(.021*u-i*.5)+3*cos(.009*u)+.68*sin(.59*u)
    const m=(a,opacity=1,brt=1)=>[...o.leaf(x,a/1600),...uv(x,Math.max(y,a)),opacity,brt]
    return [[...o.leaf(x,(y-12)/1600),...uv(x,y),0,.24],m(y,.47,.28),m(y,1,1.042),m(y+4),m(1600)]
   }
   let p=row(0)
   for(let j=1;j<=204;j++){
     let q=row(j/204)
     cell(p[0],q[0],q[1],p[1]);cell(p[2],q[2],q[3],p[3]);cell(p[3],q[3],q[4],p[4]);p=q
   }
 }
 // Sunlit cumulus cels float on two foreground planes. A common bank
 // crosses the end of a view; it is not attached to the paper plane.
 function bank(o,i,t,late,at){
   const enter=o.enter,dir=enter?1:-1,adv=o.d
   if(adv<.001||adv>.85)return
   const a=ease(adv/.044),m=(enter?folds[i]:bend[i])
   if(a<.0002)return
   const r=i*2.67+(enter?1.5:.1)
   const tilt=o.tilt/o.scale
   const heightFactor=port&&!enter?(frames[i][6]+22)/1600:1
   const L=o.y+(enter?0:o.scale*heightFactor)+tilt*(.5-o.left-o.scale*.5)
   // Relative wind and two different heights along a cloud bank.
   function billow(cx,z,w,h,mirror,alpha,slant=0,back=1){
     const left=cx-w*.5,top=L+z-h*.69-dir*height*(enter?.43:.81)*(1-ease(adv/.081)),ta=alpha*a
     if(ta<=0||left>1||left+w<0||top>1+Math.abs(tilt)+.14||top+h<-.15-Math.abs(tilt))return
     const pt=(x,y)=>[left+x*w,top+y*h+(tilt+slant)*(left+x*w-.5),mirror?1-x:x,y,ta,back*(1+.058*late),back*(1-.112*late),back*(1-.167*late)]
     full(cloud,pt(0,0),pt(1,0),pt(1,1),pt(0,1))
   }
   const walk=sin(r)*.061+.023*sin(t*.17+i)+.117*(adv-.5)*cos(i+4)
   const height=(port?.166:.366)*(1+.25*sin(r*1.745))*(.73+.27*ease(adv/.196))
   const home=.5+walk
   billow(home,.0,1.93,height,m<0,1,0,.998)
   const sweep=ease(adv/.22)
   billow(.21+.61*(cos(r)>0)+walk*2.51,dir*.16*height*sin(r),1.21,height*1.08,m>0,.995,.064*sin(r+1)*sweep,1.016)
   billow((cos(r)>0?.031:.969)+walk*1.45,dir*.17*height,.946,height*.83,m<0,.985,-.064*sin(r)*sweep,1.023)
 }
 function distant(i,u,at,t,late,plane,vel){
   const travel=stations[i]+(u-.5)*(i===0?.108:i===8?.121:(stations[i+1]-stations[i-1])*.5)
   const dx=port?.52+.028*cos(at*1.94):.836+.07*sin(at*1.78)
   const dy=dx*(port?16/9:9/16)*822/1914
   const top=Math.max(0,Math.min(1-dy,travel-dy*.5))
   const left=(1-dx)*(.5+.36*sin(at*1.357-.31)+.08*(plane[0]-.5))
   tint(t,0,0,late,(left+plane[0]*dx)*822,(top+plane[1]*dy)*1914,vel,bay)
   full(bay,[0,0,left,top],[1,0,left+dx,top],[1,1,left+dx,top+dy],[0,1,left,top+dy],2)
   // Loose peripheral clouds closer to the lens than the harbour.
   const strength=ease(Math.min(u,1-u)*3.1)
   for(let k=0;k<2;k++){
     let side=(k+i)%2
     const w=(port?.745:.57)*(1+.19*sin(i*2.18))
     let x=(side?1-w*.46:-w*.46)+.063*sin(at*3+k*4+t*.115)
     let y=.55+(k-.5)*.685+sin(i*1.1)*.135+(.5-u)*.979
     const h=w*(port?.1875:.575)
     let pt=(a,b)=>[x+a*w,y+b*h,side?a:1-a,b,.865*strength,1+.006*late,1-.09*late,1-.18*late]
     full(cloud,pt(0,0),pt(1,0),pt(1,1),pt(0,1))
   }
 }
 const motes=[]
 function shot(at,t,speed,plane,still){
   const i=Math.min(8,Math.floor(at)),f=at-i
   const u=state(f,.302),late=ease((at-6.9)*.51),vel=clamp(Math.abs(speed)*1.77)
   if(still||t<lastT||t-lastT>.41)motes.length=0
   lastT=t
   if(vel>.055&&!still)motes.push({places:[],t,vel})
   while(motes.length&&(t-motes[0].t>.88||motes.length>90))motes.shift()
   if(u>0&&u<1)distant(i,u,at,t,late,plane,vel)
   for(const enter of [false,true]){
     const o=framing(i,enter,u,port,plane)
     const j=o.i,d=o.d,fade=1-ease((d-.655)/.122)
     if(d>.81)continue
     if(d<(port&&o.enter?.698:.593)){
       const scene=prepare(j)
       const {to,from,box}=locator(j,o)
       const [l,top,w,h]=box,[x,y]=from(plane[0],plane[1])
       const height=port?(frames[j][6]+22)/1600:1
       const vertex=(u,v)=>[...o.point(u,v),(l+w*u)/1672,(top+h*v)/941]
       const travel=still?0:16*sin(t*.148+j*1.65)+5.5*sin(t*.26+j)
       tint(t,j===9?1:0,travel,late,x,y,vel,scene.map)
       full(raw[j],vertex(0,0),vertex(1,0),vertex(1,height),vertex(0,height),1)
       if(motes.length&&motes.at(-1).t===t)motes.at(-1).places[j]=[x,y]
       const history=motes.filter(p=>p.places[j]).map(p=>[...p.places[j],t-p.t,p.vel])
       animateSet(g,scene,cloud,t,to,history,still,port,o.d)
       if(d>.0002)bank(o,i,t,late,at)
       if(port&&(o.enter||d<.405))paper(j,o)
     }else if(d>.0002)bank(o,i,t,late,at)
   }
   flush()
 }
 g.tex(cloud);g.tex(bay)
 return {shot,prepare,resize(w,h,v){port=v;g.resize(w,h)},get count(){return g.size}}
}


// Retain the camera track and moving cels after GPU context loss. A single
// affine projection per part avoids triangle seams on raster-only devices.
function softGraphics(canvas){
 const ctx=canvas.getContext('2d',{alpha:false})
 let tex,w,h
 const idle=()=>{}
 function cell(a,b,c,d){
   const u0=Math.min(a[2],b[2]),v0=Math.min(a[3],d[3])
   const sw=Math.abs(b[2]-a[2]),sh=Math.abs(d[3]-a[3])
   if(sw<=0||sh<=0||a[4]===0)return
   ctx.setTransform(w*(b[0]-a[0]),h*(b[1]-a[1]),w*(d[0]-a[0]),h*(d[1]-a[1]),w*a[0],h*a[1])
   ctx.globalAlpha=a[4]??1
   if(b[2]<a[2]){ctx.translate(1,0);ctx.scale(-1,1)}
   ctx.drawImage(tex,u0*tex.width,v0*tex.height,sw*tex.width,sh*tex.height,0,0,1,1)
 }
 return {soft:true,cell,tex:idle,flush:idle,tint:idle,use(image){tex=image},
   resize(x,y){canvas.width=w=x;canvas.height=h=y}}
}
window.lowTide=(canvas,raw,bay,cloud,frames)=>window.mountCoast(canvas,raw,bay,cloud,frames,true)


})()
