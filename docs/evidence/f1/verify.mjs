import {readFileSync,writeFileSync,readdirSync} from 'node:fs';
import {execFileSync} from 'node:child_process';
import {createHash} from 'node:crypto';
import {buildPreview} from '../../../scripts/build-preview.mjs';
const sha=b=>createHash('sha256').update(b).digest('hex');
const base='fb679968bee04e595ada60b7a66d9dd01584ae68';
const original=JSON.parse(execFileSync('git',['show',base+':package-lock.json'],{encoding:'utf8'}));
const current=JSON.parse(readFileSync('package-lock.json'));
const changed=[],added=[],removed=[];
for(const [name,p] of Object.entries(current.packages)) {
 if(!name)continue;
 if(!original.packages[name])added.push({name,version:p.version});
 else if(JSON.stringify(original.packages[name])!==JSON.stringify(p))changed.push({name,before:original.packages[name].version,after:p.version});
}
for(const name of Object.keys(original.packages))if(!(name in current.packages))removed.push(name);
const allowedChange=name=>name==='node_modules/esbuild'||name.startsWith('node_modules/@esbuild/');
if(changed.some(p=>!allowedChange(p.name)||p.before!=='0.28.1'||p.after!=='0.28.2')||removed.length||added.some(p=>!['node_modules/@modelcontextprotocol/ext-apps','node_modules/@standard-schema/spec'].includes(p.name)))throw new Error('Unexpected dependency change');
writeFileSync('docs/evidence/f1/lockfile-diff.json',JSON.stringify({base,added,changed,removed,rootDevDependencies:current.packages[''].devDependencies},null,2)+'\n');
const files=execFileSync('git',['ls-files','blender_addon','src/bridge/client.ts'],{encoding:'utf8'}).trim().split(/\r?\n/);
const normalized=b=>b.toString('utf8').replace(/\r\n/g,'\n');
const protectedFiles=files.map(path=>({path,sha256:sha(readFileSync(path)),baselineWorkingCopySha256:sha(readFileSync('../bridge/'+path)),
  canonicalSha256:sha(normalized(readFileSync(path))),baselineCanonicalSha256:sha(normalized(execFileSync('git',['show',base+':'+path])))}));
if(protectedFiles.some(p=>p.canonicalSha256!==p.baselineCanonicalSha256))throw new Error('Protected source content changed');
const a=buildPreview().html,b=buildPreview().html;
if(a!==b||a!==readFileSync('dist/ui/preview.html','utf8'))throw new Error('Non-repeatable build');
const licenses=JSON.parse(readFileSync('ui/preview/components.json'));
for(const c of licenses)if(!readFileSync('ui/preview/licenses/'+c.file).equals(readFileSync('dist/ui/licenses/'+c.file)))throw new Error('Distribution license mismatch');
const embedded=JSON.parse(/id="third-party-notices">(.*?)<\/script>/s.exec(a)[1]);
for(const c of licenses)if(embedded.find(e=>e.name===c.name)?.text!==readFileSync('ui/preview/licenses/'+c.file,'utf8'))throw new Error('Embedded license mismatch');
for(const name of ['off','on','initialize']) {
 const expected=readFileSync('tests/fixtures/preview/'+name+'.sha256','utf8').split(' ')[0];
 if(sha(readFileSync('tests/fixtures/preview/'+name+'.json'))!==expected)throw new Error('Reference hash mismatch');
}
for(const file of ['scripts/build-preview.mjs','scripts/preview-licenses.mjs','tests/browser/preview.mjs','tests/browser/preview-host.js','tests/helpers/preview-fetch.mjs'])execFileSync(process.execPath,['--check',file]);
const git=(...args)=>execFileSync('git',args,{encoding:'utf8'}).trim();
writeFileSync('docs/evidence/f1/integrity.json',JSON.stringify({base,implementationCommit:git('rev-parse','HEAD'),generatedAtUtc:new Date().toISOString(),consolidationHead:git('-C','../bridge','rev-parse','HEAD'),consolidationStatus:git('-C','../bridge','status','--short'),node:process.version,platform:process.platform,protectedFiles,repeatableUiSha256:sha(a),licenseCopiesMatch:true,embeddedLicenseTextsMatch:true,referenceHashesMatch:true,scriptSyntaxChecks:true,licenseFileNames:readdirSync('dist/ui/licenses')},null,2)+'\n');
console.log('Lockfile scope, protected files, reference hashes, repeated UI build and shipped licenses verified.');
