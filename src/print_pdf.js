const {chromium}=require('playwright');
(async()=>{const b=await chromium.launch();const p=await b.newPage();
await p.goto('file://'+process.argv[2],{waitUntil:'load'});await p.waitForTimeout(1200);
await p.pdf({path:process.argv[3],format:'Letter',printBackground:true,margin:{top:'0.45in',bottom:'0.5in',left:'0.5in',right:'0.5in'}});
await b.close();})();
