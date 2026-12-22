const {test}=require('node:test'),assert=require('node:assert/strict'),fs=require('node:fs'),path=require('node:path');
const root=path.resolve(__dirname,'..'),read=f=>fs.readFileSync(path.join(root,f)),core=require('../assets/core.js'),{SAMPLES}=require('../assets/data.js');
const FILES={eme:'sample',direct:'sample-direct'},csv=SAMPLES.eme.text,sig=SAMPLES.eme.sig,bytes=t=>new TextEncoder().encode(t);

test('predictions agree with NASA JPL reference values',()=>{
  const {station,rows}=JSON.parse(read('tests/jpl_reference.json'));assert.ok(rows.length>=16);
  for(const [p,freq,u,hz,el] of rows){const s={...station,freq,path:p};
    assert.ok(Math.abs(core.predict(u,s)-hz)<.3,`${p} ${u}`);assert.ok(Math.abs(core.elevation(u,s)-el)<.01)}
});
for(const k in FILES)test(`${FILES[k]}: built-in copy equals the example file and verifies`,async()=>{
  assert.ok(Buffer.from(SAMPLES[k].text).equals(read(`examples/${FILES[k]}.csv`)));
  assert.deepEqual(SAMPLES[k].sig,JSON.parse(read(`examples/${FILES[k]}.sig.json`)));
  assert.equal((await core.verify(bytes(SAMPLES[k].text),SAMPLES[k].sig)).status,'valid');
});
test('tampering, edited hash, unsigned and broken signatures are told apart',async()=>{
  const st=async(t,s)=>(await core.verify(bytes(t),s)).status;
  assert.equal(await st(csv.replace('3525.11','3525.111'),sig),'changed');
  assert.equal(await st(csv,{...sig,sha256:'0'.repeat(64)}),'hash-edited');
  assert.equal(await st(csv,null),'unsigned');
  for(const bad of [{...sig,signature:'abc'},{...sig,algorithm:'none'},{...sig,public_key:null},{}])assert.equal(await st(csv,bad),'unreadable');
});
test('key comparison',async()=>{
  const {fp}=await core.verify(bytes(csv),sig);
  assert.equal(core.keyMatch(fp.match(/.{4}/g).join(' ').toUpperCase(),fp),'match');
  assert.equal(core.keyMatch('0'.repeat(64),fp),'mismatch');assert.equal(core.keyMatch(fp.slice(0,32),fp),'invalid');
  assert.equal(core.keyMatch('',fp),'empty');assert.equal(core.keyMatch(fp,null),'no-key');
});
test('statistics and checklist on the sample',()=>{
  const r=core.parse(csv);assert.equal(r.stats.n,717);assert.equal(r.stats.gaps,1);assert.equal(r.stats.longest,480);
  assert.deepEqual(core.checks(r).map(c=>c[0]),[false,true,true,true,false,false]);
  const wrong=core.parse(csv.replace('# lon: -100.0','# lon: 80'));assert.ok(wrong.stats.below>0);assert.equal(core.checks(wrong)[2][0],false);
});
test('bad recordings are refused',()=>{
  const last=csv.trimEnd().split('\n').at(-1);
  for(const [a,b] of [['2026-12-19T20:47:00Z','2026-02-30T20:47:00Z'],['3525.11','Infinity'],['3525.11',''],['utc,offset_hz','utc,predicted_hz'],['# lat: 40.0','# lat: 100'],['# lat: 40.0','# lat: 40\n# lat: 41'],['# path: eme','# path: mars'],['3525.11,-20.1','3525.11']]){
    assert.ok(csv.includes(a));assert.throws(()=>core.parse(csv.replace(a,b)),Error,b)}
  assert.throws(()=>core.parse(csv+last+'\n'),/share the time/);
});
test('Windows line endings, unsorted rows and a missing SNR are accepted',()=>{
  assert.equal(core.parse(csv.replaceAll('\n','\r\n')).stats.n,717);
  const l=csv.trimEnd().split('\n');[l[20],l[21]]=[l[21],l[20]];assert.equal(core.parse(l.join('\n')).stats.sorted,false);
  assert.equal(core.parse(csv.replace('3525.11,-20.1','3525.11,')).rows[0].snr,null);
});
test('the record never claims a public timestamp',async()=>{
  const p=core.parse(csv),r=core.record(p,await core.verify(bytes(csv),sig),sig);
  assert.equal(r.public_timestamp,null);assert.equal(r.source,'simulated');assert.equal(r.signature_check,'valid');
  assert.equal(core.analysis(p).trim().split('\n').length,718);
});

test('IQ candidates have a prominent quality warning, not a measurement assertion',()=>{
  const t=csv.replace('# source: simulated','# source: iq_candidate_unverified\n# ingest_method: iq-candidate-fft-v2\n# iq_windows_total: 20\n# iq_candidate_windows: 2');
  const result=core.parse(t), checks=core.checks(result);
  assert.ok(checks.some(([ok,text])=>!ok&&text.includes('2 of 20')&&text.includes('not proof')));
});
