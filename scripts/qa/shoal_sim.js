#!/usr/bin/env node
/* Every real shoal under half a metre that a boat can run onto in a straight line (about 120 of them, by the soundings of
   the charts): is it told, and how long before — at 10, 25 and 45 km/h, by the navigator's own functions taken out of
   site/*.js, with a clock moved by hand. Before 26.12.2026, at 45 km/h: 12 of 123 were not told, 28 in under ten seconds.

   node scripts/qa/shoal_sim.js [LEVEL in metres, -0.9]      (exit code 1 on a failure; about a minute)
*/
'use strict';
const fs=require('fs'),path=require('path');
const S=path.join(__dirname,'..','..','site')+path.sep;
const src={}; for(const f of ['app','geo','way','ice','nogps','retrace']) src[f]=fs.readFileSync(S+f+'.js','utf8').replace(/\r\n/g,'\n');
function fn(file,name){ const s=src[file]; let i=s.search(new RegExp('^(async )?function '+name+'\\(','m')); if(i<0) throw new Error('no '+name);
  const j=s.indexOf('\n}\n',i); return s.slice(i,j+2)+'\n'; }
function ln(file,re){ const m=src[file].match(re); if(!m) throw new Error('no '+re); return m[0]+'\n'; }
let T=Date.parse('2026-07-15T10:00:00Z');
const clock={get t(){return T},set t(v){T=v}};
const RealDate=Date;
class FDate extends RealDate{ constructor(...a){ if(a.length) super(...a); else super(T);} static now(){return T} }
const code=`
const state={settings:{shallow:1.5,voice:true,levelHand:null,arrivalR:30,sound:true},ctx:null,live:null,M:[],R:[],fresh:null};
const chartState={gridIndex:null,gridFiles:new Map(),isoLines:null};
const geo={me:null,sog:null,cog:null,cogT:0,follow:'free'}; const nav={}; const DEMO={on:false}; const trk={cur:null}; const guard={on:false};
const store={get:(k,d)=>d,set(){}}; const layers={}; const REEDS={polys:[],loaded:false};
const SAID=[],LOG=[],BEEP=[]; const say=(t,o)=>{SAID.push([Date.now(),t]); voiceState.lastT=Date.now()}; const voiceState={last:'',lastT:Date.now()};
const logEvent=(k,v)=>LOG.push([Date.now(),k,v]); const beep=(k)=>BEEP.push([Date.now(),k]); const navigator={vibrate(){}}; const toast=(t)=>LOG.push([Date.now(),'toast',t]); const mobVoice=()=>{}; const towerPlace=()=>false;
const fetch=()=>new Promise(()=>{}); const areaBans=()=>[]; const ICE_CAUSE={};
const plural=(n,a,b,c)=>{n=Math.abs(n)%100;const k=n%10;return n>10&&n<20?c:k===1?a:k>=2&&k<=4?b:c};
const esc=(x)=>x; const ic=()=>''; const fmtDist=(d)=>Math.round(d)+' м'; const ymd=(d)=>new Date(+d).toISOString().slice(0,10); const todayYmd=()=>ymd(new Date());
const poiLabel=(r)=>r.title;
`+ln('app',/^const toRad = .*$/m)+fn('app','distM')+fn('app','bearing')+ln('app',/^const angleDiff = .*$/m)+fn('geo','destPoint')
+ln('app',/^const DANGER_R = 40;/m)+ln('app',/^const dangers = .*$/m)+fn('app','dangersNear')+fn('app','gridFile')+fn('app','gridKnown')+fn('app','gridDepth')
+ln('app',/^const LEVEL_HAND_MS.*$/m)+ln('app',/^const levelByHand.*$/m)+fn('app','levelNow')+fn('app','levelAuto')+fn('app','levelAged')+ln('app',/^const fmtM =.*$/m)+fn('app','depthAt')+fn('app','distToSegmentM')+fn('app','nearestOnSegment')
+fn('app','isIceMonth')+ln('app',/^const NAV_KNOWN.*$/m)+fn('app','navigationState')+fn('app','depthSource')
+src.way.slice(src.way.indexOf('let channelList'),src.way.indexOf("/* ---------- «Вести» pressed at home"))
+ln('ice',/^const iceMonthNow.*$/m)+fn('ice','onFootNow')
+ln('nogps',/^const NOGPS.*$/m)+src.nogps.slice(src.nogps.indexOf('const lost = {'),src.nogps.indexOf('};',src.nogps.indexOf('const lost = {'))+3)
+src.nogps.slice(src.nogps.indexOf('class StepDetector'),src.nogps.indexOf('const stepper'))
+ln('geo',/^const courseValid.*$/m)+src.geo.slice(src.geo.indexOf('let HAZARDS = null;'),src.geo.indexOf('function drawNavHazards'))+fn('geo','hazardAhead')
+src.geo.slice(src.geo.indexOf('const onIceNow = '),src.geo.indexOf('// «Где вы»: a ban area'))
+fn('geo','reedsAt')+fn('geo','updateReeds')+src.geo.slice(src.geo.indexOf('const dangerClose'),src.geo.indexOf('function navBanner'))
+fn('geo','sayDist')+fn('geo','sayDepth')+fn('geo','sayWhere')+ln('geo',/^const SAY_MARKS.*$/m)+ln('geo',/^const dangerSaid =.*$/m)+ln('geo',/^const rockTold =.*$/m)+fn('geo','shoalNew')+fn('geo','shoalSay')+fn('geo','navVoice')+fn('geo','turnWords')+`
return {state,chartState,geo,nav,dangers,REEDS,SAID,LOG,BEEP,distM,bearing,destPoint,angleDiff,dangersNear,gridDepth,gridKnown,depthAt,levelNow,shoalAhead,updateReeds,navVoice,hazardAhead,hazards,channels,channelNear,onFairway,wayBlock,wayStep,onFootNow,onIceNow,lost,StepDetector,navigationState,voiceState,distToSegmentM,courseValid,guard};
`;
const A=new Function('Date',code)(FDate);
const J=(f)=>JSON.parse(fs.readFileSync(S+f,'utf8'));
A.state.ctx=J('data/context.json'); const pts=J('data/points.json'); A.state.R=pts.reports; A.state.M=pts.markers;
const idx=J('data/depth_grid.json'); idx.files.sort((a,b)=>(a.priority??9)-(b.priority??9)); A.chartState.gridIndex=idx;
function loadGrid(f){ const j=J(f.file),b=Buffer.from(j.data,'base64'),u=new Uint16Array(b.length>>1); for(let i=0;i<u.length;i++)u[i]=b[2*i]|(b[2*i+1]<<8); A.chartState.gridFiles.set(f.file,{...j,data:null,u,loading:false}); }
idx.files.forEach(loadGrid);
{ const cells=new Map(); const j=J('data/depth_dangers.json'); for(const [lat,lon,depth,src] of j.points){const k=`${Math.round(lat/0.002)},${Math.round(lon/0.004)}`; if(!cells.has(k))cells.set(k,[]); cells.get(k).push({lat,lon,depth,src});} A.dangers.cells=cells; A.dangerPts=j.points; A.dangers.rocks=(j.rocks||[]).map(([lat,lon])=>({lat,lon})); }
{ const gj=J('data/depth_chart_isobaths.geojson'),lines=[]; for(const f of gj.features){const depth=+f.properties.depth_m; const parts=f.geometry.type==='MultiLineString'?f.geometry.coordinates:[f.geometry.coordinates]; for(const part of parts){const p=part.map(([lo,la])=>[la,lo]); let s=90,w=180,n=-90,e=-180; for(const[la,lo]of p){s=Math.min(s,la);n=Math.max(n,la);w=Math.min(w,lo);e=Math.max(e,lo);} lines.push({depth,pts:p,s,w,n,e});}} A.chartState.isoLines=lines; }
{ const g=J('data/reeds.json'); for(const f of g.features){ if(f.properties.k!=='reed'&&f.properties.k!=='wet')continue; const polys=f.geometry.type==='Polygon'?[f.geometry.coordinates]:f.geometry.type==='MultiPolygon'?f.geometry.coordinates:[]; for(const pg of polys){const ring=pg[0];let s=90,n=-90,w=180,e=-180;for(const[x,y]of ring){s=Math.min(s,y);n=Math.max(n,y);w=Math.min(w,x);e=Math.max(e,x);}A.REEDS.polys.push({ring,s,n,w,e});}} A.REEDS.loaded=true; }
A.setLevel=(m)=>{A.state.live=m==null?null:{level:{depth_correction:{m}}}};
A.clock=clock; A.J=J; A.S=S;
A.resetNav=(target,o={})=>{ for(const k of Object.keys(A.nav)) delete A.nav[k]; Object.assign(A.nav,{on:true,target:{title:'Точка',...target},start:null,d:null,arrived:false,hold:false,offSince:0,offCourse:null,hazard:null,depth:null,depthT:0,retrace:null,inReeds:false,reedsIn:0,reedsOut:0,blind:false,blindSince:0,said:{led:true},holdAsk:false,drift:false,mob:null,block:null,blockT:0,blockSeen:0,fair:null,hazardSeen:{},shoalT:0},o); A.SAID.length=0;A.LOG.length=0;A.BEEP.length=0; A.geo.hist=[]; };
// one fix: the same order as navOnFix (main): updateReeds → wayStep → offCourse → hazard → shoal each 3 s → navVoice
A.fix=(p,cog,kmh,acc=5)=>{ const {geo,nav}=A; geo.me={lat:p.lat,lon:p.lon,acc,t:T}; geo.sog=kmh/3.6; geo.cog=cog; geo.cogT=T; if(kmh>7)A.lost.fastT=T; if(kmh<2)A.lost.goT=0; else if(!A.lost.goT)A.lost.goT=T;
  const me=geo.me; nav.d=A.distM(me,nav.target); nav.brg=A.bearing(me,nav.target);
  A.updateReeds(me); A.wayStep(me);
  const hz=A.hazardAhead(me); nav.hazard=hz;
  if(T-(nav.shoalT||0)>3000-1){ nav.shoalT=T; nav.shoal=!nav.inReeds?A.shoalAhead(me):null; }
  A.navVoice(); };
// a straight run from a to b
A.run=(a,b,kmh,{onStep,level=-0.9,targetBeyond=5000}={})=>{ A.setLevel(level); const brg=A.bearing(a,b),L=A.distM(a,b),v=kmh/3.6; const tgt=A.destPoint(b,brg,targetBeyond); A.resetNav(tgt); const t0=T; let n=0; for(let d=0;d<=L;d+=v){ T+=1000; const p=A.destPoint(a,brg,d); A.fix(p,brg,kmh); if(onStep)onStep(p,d,T,n++); } return {t0,L,v,brg}; };

/* ---------- the runs ---------- */
const LV = +(process.argv[2] ?? -0.9);
A.setLevel(LV);
const soundings = JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'research', 'soundings.geojson'), 'utf8')).features;
const real = new Set(soundings.map((f) => `${f.geometry.coordinates[1]},${f.geometry.coordinates[0]}`));
// The truth: what is printed on the charts, and the points of the danger list that are not from them.
// What was looked at by eye counts as it was read then (null — no depth at all: a compass, a light), and where the rock is.
const eye = new Map(JSON.parse(fs.readFileSync(path.join(__dirname, '..', '..', 'research', 'rock_marks.json'), 'utf8')).marks.map((m) => [`${m.lat},${m.lon}`, m]));
const truth = soundings.filter((f) => f.properties.used_in_model).map((f) => {
  const [lon, lat] = f.geometry.coordinates, k = `${lat},${lon}`;
  const m = eye.get(k), at = m?.rocks?.[0];
  return { lat: at ? at[0] : lat, lon: at ? at[1] : lon, d: m ? m.depth_m : f.properties.depth_m };
}).filter((t) => t.d != null);
for (const z of A.dangerPts) if (!real.has(`${z[0]},${z[1]}`)) truth.push({ lat: z[0], lon: z[1], d: z[2] });
const cells = new Map();
for (const t of truth) { const k = `${Math.round(t.lat / 0.001)},${Math.round(t.lon / 0.002)}`; if (!cells.has(k)) cells.set(k, []); cells.get(k).push(t); }
const near = (p, r) => {
  const o = [], i = Math.round(p.lat / 0.001), j = Math.round(p.lon / 0.002);
  for (let a = -1; a <= 1; a++) for (let b = -1; b <= 1; b++) for (const t of cells.get(`${i + a},${j + b}`) || []) if (A.distM(p, t) <= r) o.push(t);
  return o;
};
// A straight 2,5 km over at least a metre of water, then the shoal.
const cases = [];
let s = 7;
for (const t of truth.filter((x) => x.d + LV < 0.5)) {
  const ways = [];
  for (let b = 0; b < 360; b += 22.5) {
    const start = A.destPoint(t, (b + 180) % 360, 2500);
    let ok = true;
    for (let d = 0; d < 2455 && ok; d += 20) {
      const q = A.destPoint(start, b, d), g = A.gridDepth(q);
      if (g == null || g + LV < 1 || near(q, 20).some((z) => z.d + LV < 1)) ok = false;
    }
    if (ok) ways.push({ t, b, start });
  }
  if (ways.length) { s = (s * 7919 + 13) % 10007; cases.push(ways[s % ways.length]); }
}
let bad = cases.length < 80 ? 1 : 0;
console.log(`shoals with a straight way onto them: ${cases.length}`);
for (const kmh of [10, 25, 45]) {
  const lead = [], none = [];
  for (const c of cases) {
    A.run(c.start, c.t, kmh, { level: LV, targetBeyond: 5000 });
    const end = A.clock.t;
    // Told: any words about a shoal in the last 700 m or two minutes.
    const w = A.SAID.filter((x) => /мелко:|Мель!/.test(x[1])).map((x) => (end - x[0]) / 1000).filter((x) => x <= Math.max(120, 700 / (kmh / 3.6)));
    if (w.length) lead.push(Math.max(...w)); else none.push(c);
  }
  lead.sort((a, b) => a - b);
  const late = lead.filter((x) => x < 12).length, ok = none.length === 0 && late <= cases.length * 0.02;
  if (!ok) bad += 1;
  console.log(`${ok ? 'ok   ' : 'WRONG'} ${kmh} km/h: told ${lead.length} of ${cases.length}, the first words ${Math.round(lead[0])} s before at the latest, half of them ${Math.round(lead[lead.length >> 1])} s; under 12 s — ${late}`);
  for (const c of none.slice(0, 5)) console.log(`       not told: ${c.t.lat.toFixed(5)}, ${c.t.lon.toFixed(5)} (${c.t.d} m by the chart), course ${c.b}°`);
}
console.log(bad ? `FAILED: ${bad}` : 'ALL OK');
process.exit(bad ? 1 : 0);
