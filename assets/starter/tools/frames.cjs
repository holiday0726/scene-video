const fs=require('node:fs'),path=require('node:path'), {pathToFileURL}=require('node:url');
const {chromium}=require('playwright-core');
const [dir,kind]=process.argv.slice(2);
const shot=JSON.parse(fs.readFileSync(path.join(dir,'shot.json'),'utf8'));
const cache=path.join(process.env.HOME||"",".cache/ms-playwright");
const installed=fs.existsSync(cache)?fs.readdirSync(cache).filter(x=>/^chromium-[0-9]+$/.test(x)).sort().reverse().map(x=>path.join(cache,x,"chrome-linux64/chrome")):[];
const executablePath=process.env.CHROME_PATH||[chromium.executablePath(),'/usr/bin/chromium','/usr/bin/google-chrome',...installed].find(p=>fs.existsSync(p));
const n=shot.frames;
const samples=kind==='sample'?[...new Set([0,Math.floor(n*.23),Math.floor(n*.62),n-1])]:Array.from({length:n},(_,i)=>i);
const jobs=Math.min(samples.length,Math.max(1,parseInt(process.env.WORKERS)||4));
async function run(worker){
 const b=await chromium.launch({executablePath,args:['--allow-file-access-from-files','--enable-unsafe-swiftshader','--disable-dev-shm-usage']});
 try{
  const p=await b.newPage({viewport:{width:1920,height:1080}});
  await p.addInitScript(s=>window.__T=s,shot);
  await p.goto(pathToFileURL(path.resolve('stage.html')).href);
  await p.waitForFunction(()=>window.frame||window.failure);
  const failure=await p.evaluate(()=>window.failure);if(failure)throw Error(failure);
  for(let i=worker;i<samples.length;i+=jobs){
   const f=samples[i], jpg=await p.evaluate(f=>window.frame(f),f);
   fs.writeFileSync(path.join(dir,String(f).padStart(5,'0')+'.jpg'),Buffer.from(jpg,'base64'));
  }
 }finally{await b.close()}
}
Promise.all(Array.from({length:jobs},(_,i)=>run(i))).catch(err=>{console.error(err);process.exitCode=1})
