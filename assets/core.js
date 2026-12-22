// Everything that decides an answer lives here, apart from the drawing code, so it can be tested.
// Tests: node --test tests/core.test.cjs
const MoonCore=(()=>{
// Predicted Doppler, worked out only from the file header and the clock.
// Moon position: Meeus, Astronomical Algorithms, ch. 47 (coefficients as in the open ERFA library).
const C=299792458, RAD=Math.PI/180, MOON_R=1737400;
// each row: multiples of D, M, M', F; then longitude (deg) and distance (m)
const LR=[
  [0,0,1,0,6.288774,-20905355.0],[2,0,-1,0,1.274027,-3699111.0],[2,0,0,0,0.658314,-2955968.0],[0,0,2,0,0.213618,-569925.0],[0,1,0,0,-0.185116,48888.0],
  [0,0,0,2,-0.114332,-3149.0],[2,0,-2,0,0.058793,246158.0],[2,-1,-1,0,0.057066,-152138.0],[2,0,1,0,0.053322,-170733.0],[2,-1,0,0,0.045758,-204586.0],
  [0,1,-1,0,-0.040923,-129620.0],[1,0,0,0,-0.034720,108743.0],[0,1,1,0,-0.030383,104755.0],[2,0,0,-2,0.015327,10321.0],[0,0,1,2,-0.012528,0.0],
  [0,0,1,-2,0.010980,79661.0],[4,0,-1,0,0.010675,-34782.0],[0,0,3,0,0.010034,-23210.0],[4,0,-2,0,0.008548,-21636.0],[2,1,-1,0,-0.007888,24208.0],
  [2,1,0,0,-0.006766,30824.0],[1,0,-1,0,-0.005163,-8379.0],[1,1,0,0,0.004987,-16675.0],[2,-1,1,0,0.004036,-12831.0],[2,0,2,0,0.003994,-10445.0],
  [4,0,0,0,0.003861,-11650.0],[2,0,-3,0,0.003665,14403.0],[0,1,-2,0,-0.002689,-7003.0],[2,0,-1,2,-0.002602,0.0],[2,-1,-2,0,0.002390,10056.0],
  [1,0,1,0,-0.002348,6322.0],[2,-2,0,0,0.002236,-9884.0],[0,1,2,0,-0.002120,5751.0],[0,2,0,0,-0.002069,0.0],[2,-2,-1,0,0.002048,-4950.0],
  [2,0,1,-2,-0.001773,4130.0],[2,0,0,2,-0.001595,0.0],[4,-1,-1,0,0.001215,-3958.0],[0,0,2,2,-0.001110,0.0],[3,0,-1,0,-0.000892,3258.0],
  [2,1,1,0,-0.000810,2616.0],[4,-1,-2,0,0.000759,-1897.0],[0,2,-1,0,-0.000713,-2117.0],[2,2,-1,0,-0.000700,2354.0],[2,1,-2,0,0.000691,0.0],
  [2,-1,0,-2,0.000596,0.0],[4,0,1,0,0.000549,-1423.0],[0,0,4,0,0.000537,-1117.0],[4,-1,0,0,0.000520,-1571.0],[1,0,-2,0,-0.000487,-1739.0],
  [2,1,0,-2,-0.000399,0.0],[0,0,2,-2,-0.000381,-4421.0],[1,1,1,0,0.000351,0.0],[3,0,-2,0,-0.000340,0.0],[4,0,-3,0,0.000330,0.0],
  [2,-1,2,0,0.000327,0.0],[0,2,1,0,-0.000323,1165.0],[1,1,-1,0,0.000299,0.0],[2,0,3,0,0.000294,0.0],[2,0,-1,-2,0.000000,8752.0]];
// each row: multiples of D, M, M', F; then latitude (deg)
const LB=[
  [0,0,0,1,5.128122],[0,0,1,1,0.280602],[0,0,1,-1,0.277693],[2,0,0,-1,0.173237],[2,0,-1,1,0.055413],
  [2,0,-1,-1,0.046271],[2,0,0,1,0.032573],[0,0,2,1,0.017198],[2,0,1,-1,0.009266],[0,0,2,-1,0.008822],
  [2,-1,0,-1,0.008216],[2,0,-2,-1,0.004324],[2,0,1,1,0.004200],[2,1,0,-1,-0.003359],[2,-1,-1,1,0.002463],
  [2,-1,0,1,0.002211],[2,-1,-1,-1,0.002065],[0,1,-1,-1,-0.001870],[4,0,-1,-1,0.001828],[0,1,0,1,-0.001794],
  [0,0,0,3,-0.001749],[0,1,-1,1,-0.001565],[1,0,0,1,-0.001491],[0,1,1,1,-0.001475],[0,1,1,-1,-0.001410],
  [0,1,0,-1,-0.001344],[1,0,0,-1,-0.001335],[0,0,3,1,0.001107],[4,0,0,-1,0.001021],[4,0,-1,1,0.000833],
  [0,0,1,-3,0.000777],[4,0,-2,1,0.000671],[2,0,0,-3,0.000607],[2,0,2,-1,0.000596],[2,-1,1,-1,0.000491],
  [2,0,-2,1,-0.000451],[0,0,3,-1,0.000439],[2,0,2,1,0.000422],[2,0,-3,-1,0.000421],[2,1,-1,1,-0.000366],
  [2,1,0,1,-0.000351],[4,0,0,1,0.000331],[2,-1,1,1,0.000315],[2,-2,0,-1,0.000302],[0,0,1,3,-0.000283],
  [2,1,1,-1,-0.000229],[1,1,0,-1,0.000223],[1,1,0,1,0.000223],[0,1,-2,-1,-0.000220],[2,1,-1,-1,-0.000220],
  [1,0,1,1,-0.000185],[2,-1,-2,-1,0.000181],[0,1,2,1,-0.000177],[4,0,-2,-1,0.000176],[4,-1,-1,-1,0.000166],
  [1,0,1,-1,-0.000164],[4,0,1,-1,0.000132],[1,0,-1,-1,-0.000119],[4,-1,0,-1,0.000115],[2,-2,0,1,0.000107]];
// unix seconds (UTC) -> Moon centre in metres, Earth-centred, equator and equinox of date
function moonAt(u){
  const t=((u+69.184)/86400+2440587.5-2451545)/36525, p=(...c)=>c.reduceRight((a,b)=>a*t+b,0)%360*RAD;
  const Lp=p(218.31665436,481267.88123421,-0.0015786,1/538841,-1/65194000),
    D=p(297.8501921,445267.1114034,-0.0018819,1/545868,1/113065000),
    M=p(357.5291092,35999.0502909,-0.0001536,1/24490000),
    N=p(134.9633964,477198.8675055,0.0087414,1/69699,-1/14712000),
    F=p(93.2720950,483202.0175233,-0.0036539,1/3526000,1/863310000),
    A1=p(119.75,131.849),A2=p(53.09,479264.290),A3=p(313.45,481266.484),E=1-0.002516*t-0.0000074*t*t,S=Math.sin;
  let l=0.003958*S(A1)+0.001962*S(Lp-F)+0.000318*S(A2), r=385000560,
    b=-0.002235*S(Lp)+0.000382*S(A3)+0.000175*S(A1-F)+0.000175*S(A1+F)+0.000127*S(Lp-N)-0.000115*S(Lp+N);
  for(const [d,m,n,f,cl,cr] of LR){const a=d*D+m*M+n*N+f*F,e=E**Math.abs(m);l+=cl*e*S(a);r+=cr*e*Math.cos(a)}
  for(const [d,m,n,f,cb] of LB)b+=cb*E**Math.abs(m)*S(d*D+m*M+n*N+f*F);
  const lo=Lp+l*RAD,la=b*RAD,ob=(23.4392911-0.0130042*t)*RAD,
    x=r*Math.cos(la)*Math.cos(lo),y=r*Math.cos(la)*S(lo),z=r*S(la);
  return [x,y*Math.cos(ob)-z*S(ob),y*S(ob)+z*Math.cos(ob)];
}
// station in the same frame, turning with the Earth (WGS84)
function stationAt(u,s){
  const d=u/86400+2440587.5-2451545,t=d/36525,
    th=((280.46061837+360.98564736629*d+0.000387933*t*t)%360+s.lon)*RAD,
    e2=0.00669437999014,sl=Math.sin(s.lat*RAD),cl=Math.cos(s.lat*RAD),n=6378137/Math.sqrt(1-e2*sl*sl);
  return [(n+s.alt)*cl*Math.cos(th),(n+s.alt)*cl*Math.sin(th),(n*(1-e2)+s.alt)*sl];
}
const dist=(a,b)=>Math.hypot(a[0]-b[0],a[1]-b[1],a[2]-b[2]);
// length of the radio path that ends at the station at time u, with light travel time
function pathLen(u,s){
  const me=stationAt(u,s);let down=3.8e8,m,up=3.8e8;
  for(let i=0;i<4;i++){m=moonAt(u-down/C);down=dist(m,me)-MOON_R}
  if(s.path!=='eme')return down;
  for(let i=0;i<4;i++)up=dist(m,stationAt(u-(down+up)/C,s))-MOON_R;
  return down+up;
}
const predict=(u,s)=>-s.freq*(pathLen(u+5,s)-pathLen(u-5,s))/10/C;
function elevation(u,s){
  const me=stationAt(u,s),m=moonAt(u),v=m.map((x,i)=>x-me[i]),h=Math.hypot(...v),a=s.lat*RAD,r=Math.hypot(me[0],me[1]),
    up=[Math.cos(a)*me[0]/r,Math.cos(a)*me[1]/r,Math.sin(a)];
  return Math.asin((v[0]*up[0]+v[1]*up[1]+v[2]*up[2])/h)/RAD;
}

// ---------- reading a recording: strict, because a wrong date or a doubled row would skew the result quietly
const number=(v,label)=>{if(v===undefined||!/^[-+]?(\d+\.?\d*|\.\d+)(e[-+]?\d+)?$/i.test(v)||!isFinite(v))throw Error(`${label} must be a number.`);return Number(v)};
function utc(v,label){
  const m=/^(\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d)(?:\.(\d{1,3}))?Z$/.exec(v||''),t=m?Date.parse(v):NaN;
  if(!isFinite(t)||new Date(t).toISOString()!==`${m[1]}.${(m[2]||'').padEnd(3,'0')}Z`)throw Error(`${label} needs a real UTC time such as 2026-12-19T20:47:00Z.`);
  if(t<Date.UTC(1950,0,1)||t>=Date.UTC(2101,0,1))throw Error(`${label} is outside 1950 to 2100.`);
  return t/1000;
}
function parse(text){
  const meta=Object.create(null),rows=[];let cols=null,sorted=true;
  text.replace(/^\uFEFF/,'').split(/\r?\n/).forEach((raw,i)=>{
    const ln=raw.trim(),at=`Line ${i+1}`;if(!ln)return;
    if(ln[0]==='#'){const m=/^#\s*(\w+)\s*:\s*(.*)$/.exec(ln);if(!m)return;const k=m[1].toLowerCase();
      if(k in meta)throw Error(`The header lists ${k} twice.`);meta[k]=m[2].trim();return}
    const c=ln.split(',').map(x=>x.trim());
    if(!cols){cols=c.map(x=>x.toLowerCase());if(!cols.includes('utc')||!cols.includes('offset_hz'))throw Error('The column row must include utc and offset_hz.');
      if(new Set(cols).size!==cols.length)throw Error('A column name appears twice.');return}
    if(c.length!==cols.length)throw Error(`${at} has ${c.length} values, but there are ${cols.length} columns.`);
    const get=k=>c[cols.indexOf(k)],u=utc(get('utc'),at),y=number(get('offset_hz'),`${at}: offset_hz`),q=get('snr_db');
    if(rows.length&&u<rows.at(-1).u)sorted=false;
    rows.push({u,y,snr:q?number(q,`${at}: snr_db`):null});
    if(rows.length>20000)throw Error('This demo handles up to 20,000 readings. Average the data down first.');
  });
  const s={lat:number(meta.lat,'lat in the header'),lon:number(meta.lon,'lon in the header'),alt:meta.alt_m?number(meta.alt_m,'alt_m in the header'):0,freq:number(meta.freq_hz,'freq_hz in the header'),path:meta.path};
  if(Math.abs(s.lat)>90||Math.abs(s.lon)>180||s.alt<-500||s.alt>10000)throw Error('The station position is out of range.');
  if(s.freq<=0||s.freq>1e12)throw Error('freq_hz is out of range.');
  if(s.path!=='eme'&&s.path!=='moon-to-earth')throw Error('path must be eme or moon-to-earth.');
  if(rows.length<2)throw Error('The recording needs at least two readings.');
  rows.sort((a,b)=>a.u-b.u);
  rows.forEach((r,i)=>{if(i&&r.u===rows[i-1].u)throw Error(`Two readings share the time ${iso(r.u)}.`);r.p=predict(r.u,s);r.d=r.y-r.p;r.e=elevation(r.u,s)});
  const n=rows.length,steps=rows.slice(1).map((r,i)=>r.u-rows[i].u),cadence=[...steps].sort((a,b)=>a-b)[steps.length>>1],gaps=steps.filter(x=>x>2.5*cadence),
    mean=rows.reduce((a,r)=>a+r.d,0)/n,rms=Math.sqrt(rows.reduce((a,r)=>a+r.d*r.d,0)/n),ys=rows.map(r=>r.y);
  return {meta,rows,s,stats:{n,mean,rms,spread:Math.sqrt(Math.max(0,rms*rms-mean*mean)),swing:Math.max(...ys)-Math.min(...ys),cadence,gaps:gaps.length,longest:Math.max(...steps),below:rows.filter(r=>r.e<-1).length,fraction:rms/s.freq,sorted}};
}
const iso=u=>new Date(u*1000).toISOString().replace('.000Z','Z');
const span=x=>x<120?`${+x.toFixed(1)} seconds`:x<7200?`${+(x/60).toFixed(1)} minutes`:`${+(x/3600).toFixed(1)} hours`;

// ---------- what a careful reader would ask about: [passes, text]
function checks({meta,stats:t}){
  return [
    ...(meta.ingest_method==='iq-candidate-fft-v2'?[[false,`A steady signal was found in ${meta.iq_candidate_windows||'?'} of ${meta.iq_windows_total||'?'} time blocks. That is not proof it came from the Moon, so read the detection report.`]]:meta.source==='receiver_log_unverified'?[[false,'This came from a receiver log. Nothing here confirms that the signal came from the Moon.']]:[]),
    [!t.gaps,t.gaps?`${t.gaps===1?'There is 1 gap':`There are ${t.gaps} gaps`} in the readings. The longest lasts ${span(t.longest)}.`:'There are no gaps in the readings.'],
    [!t.below,t.below?`${t.below} of ${t.n} readings were taken with the Moon below the horizon. Check the position and the clock.`:'The Moon was above the horizon for every reading.'],
    [t.fraction<5e-8,t.fraction<5e-8?`The typical miss is about 1 part in ${Number((1/t.fraction).toPrecision(2)).toLocaleString('en-US')} of the transmitted frequency.`:'The miss is large. Check the station position, times, path, frequency and clock before reading anything into it.'],
    [t.sorted,t.sorted?'The readings are in time order.':'The readings were out of order. They were sorted for the charts, and the file was not changed.'],
    [!!meta.calibration_record_id,meta.calibration_record_id?`Calibration record: ${meta.calibration_record_id}`:'No calibration record is named.'],
    [!!meta.time_uncertainty_s,meta.time_uncertainty_s?`Stated clock uncertainty: ${meta.time_uncertainty_s} seconds`:'The clock’s uncertainty isn’t stated.'],
  ];
}

// ---------- hash and signature, over the exact bytes of the file
const hex=b=>[...new Uint8Array(b)].map(x=>x.toString(16).padStart(2,'0')).join('');
const un64=(s,n)=>{if(typeof s!=='string'||!/^[\w-]+$/.test(s))throw 0;const b=Uint8Array.from(atob(s.replace(/-/g,'+').replace(/_/g,'/')),c=>c.charCodeAt(0));if(b.length!==n)throw 0;return b};
// status: unavailable, unsigned, unreadable, valid, hash-edited or changed
async function verify(bytes,sig){
  const S=globalThis.crypto&&globalThis.crypto.subtle;if(!S)return {status:'unavailable',hash:null,fp:null};
  const hash=hex(await S.digest('SHA-256',bytes));if(!sig)return {status:'unsigned',hash,fp:null};
  let fp=null;
  try{
    const k=sig.public_key;if(sig.algorithm!=='ECDSA-P256-SHA256'||k.kty!=='EC'||k.crv!=='P-256'||!/^[0-9a-f]{64}$/i.test(sig.sha256))throw 0;
    un64(k.x,32);un64(k.y,32);const raw=un64(sig.signature,64);
    const key=await S.importKey('jwk',{kty:'EC',crv:'P-256',x:k.x,y:k.y},{name:'ECDSA',namedCurve:'P-256'},true,['verify']);
    fp=hex(await S.digest('SHA-256',await S.exportKey('raw',key)));
    const ok=await S.verify({name:'ECDSA',hash:'SHA-256'},key,raw,bytes),same=sig.sha256.toLowerCase()===hash;
    return {status:ok?(same?'valid':'hash-edited'):'changed',hash,fp};
  }catch{return {status:'unreadable',hash,fp}}
}
// compares a fingerprint the reader got from the station with the key that signed the file
function keyMatch(typed,fp){const v=typed.toLowerCase().replace(/[\s:]/g,'');return !v?'empty':!/^[0-9a-f]{64}$/.test(v)?'invalid':!fp?'no-key':v===fp?'match':'mismatch'}

function record({meta,rows,s,stats:t},proof,sig){
  return {schema:'moon-miner-demo/0.2',station:meta.station||null,source:meta.source||'not stated',path:s.path,freq_hz:s.freq,
    input_sha256:meta.input_sha256||null,ingest_method:meta.ingest_method||null,instrument_id:meta.instrument_id||null,calibration_record_id:meta.calibration_record_id||null,time_reference:meta.time_reference||null,time_uncertainty_s:meta.time_uncertainty_s||null,
    utc_start:iso(rows[0].u),utc_end:iso(rows.at(-1).u),readings:t.n,gaps:t.gaps,rms_miss_hz:+t.rms.toFixed(3),
    recording_sha256:proof.hash,signature_check:proof.status,signing_key_fingerprint:proof.fp,signature:sig&&typeof sig.signature==='string'?sig.signature:null,public_timestamp:null};
}
const analysis=({rows,s})=>'utc,offset_hz,predicted_hz,difference_hz,moon_elevation_deg,snr_db,difference_fraction\n'+rows.map(r=>[iso(r.u),r.y,r.p.toFixed(3),r.d.toFixed(3),r.e.toFixed(2),r.snr??'',(r.d/s.freq).toExponential(3)].join(',')).join('\n')+'\n';
return {C,RAD,moonAt,stationAt,pathLen,predict,elevation,parse,checks,verify,keyMatch,record,analysis,iso};
})();
if(typeof module!=='undefined')module.exports=MoonCore;
