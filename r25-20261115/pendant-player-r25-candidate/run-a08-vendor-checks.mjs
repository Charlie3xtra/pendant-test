const names=['test-provider.mjs','test-dom.mjs','test-persistence-model.mjs','test-dom-persistence.mjs','test-teardown.mjs'];
const results=[];
for(const name of names){const test=await import('./vendor/a08_teardown/'+name);results.push({file:name,...await test.run()});}
if(results.some(x=>x.result!=='PASS'))throw Error('UPSTREAM_JS_FAILURE');
process.stdout.write(JSON.stringify({result:'PASS',suites:results,reported_checks_excluding_teardown_assertions:44,scope:'UPSTREAM_PURE_JS_FAKE_DOM_AND_SHARED_MEMORY_DOUBLES',A08_SQLite_copied:false,A08_SQLite_executed:false,native_browser:false,camera:false,HTTP:0}));
