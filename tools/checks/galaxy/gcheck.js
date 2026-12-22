// Type-check a Galaxy script against Blizzard's trigger libraries with plaxtony (Talv's Galaxy language service).
// usage: node gcheck.js <plaxtony package dir> <TriggerLibs dir> file.galaxy     (exit 1 on any error)
const path = require('path'), fs = require('fs');
const [plax, libdir, file] = process.argv.slice(2);
const P = path.join(plax, 'lib', 'src');
const store_1 = require(path.join(P, 'service', 'store')); const checker_1 = require(path.join(P, 'compiler', 'checker'));
const { TextDocument } = require(require.resolve('vscode-languageserver-textdocument', { paths: [plax, path.dirname(plax)] }));
const store = new store_1.Store();
function add(p) { store.updateDocument(TextDocument.create('file://' + path.resolve(p), 'galaxy', 0, fs.readFileSync(p, 'utf8'))); }
for (const f of ['natives.galaxy', 'natives_missing.galaxy', 'NativeLib_h.galaxy', 'NativeLib.galaxy', 'AI.galaxy']) { const p = path.join(libdir, f); if (fs.existsSync(p)) add(p); }
const gd = path.join(libdir, 'GameData'); if (fs.existsSync(gd)) for (const f of fs.readdirSync(gd)) if (f.endsWith('.galaxy')) add(path.join(gd, f));
// libraries the script includes (e.g. TriggerLibs/BaseAI for AIMeleeStart, as Blizzard's co-op library does), recursively
const seen = new Set();
function addIncludes(p) {
  for (const m of fs.readFileSync(p, 'utf8').matchAll(/^\s*include\s+"TriggerLibs\/([^"]+)"/gm)) {
    const q = path.join(libdir, m[1].replace(/\.galaxy$/, '') + '.galaxy');
    if (seen.has(q) || !fs.existsSync(q)) continue;
    seen.add(q); addIncludes(q); add(q);
  }
}
addIncludes(file);
add(file);
const sf = store.documents.get('file://' + path.resolve(file));
const diags = [...sf.parseDiagnostics, ...new checker_1.TypeChecker(store).checkSourceFile(sf, true)];
let n = 0;
for (const d of diags) {
  if (/couldn't be matched/.test(d.messageText)) continue;   // include paths resolve inside the game, not here
  console.log(`${d.line !== undefined ? (d.line + 1) + ':' + (d.col + 1) : ''} ${d.category === 1 ? 'ERROR' : 'WARN'} ${d.messageText}`);
  if (d.category === 1) n++;
}
console.log('errors=' + n); process.exit(n ? 1 : 0);
