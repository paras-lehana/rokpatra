// The QR maker against codes made by two other encoders, and the rules that decide what goes on the wall poster.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import { test } from 'node:test';
import { QR_BYTES, qrMatrix, qrSvg } from '../../ui/qr.js';
import { ask } from '../../work/lib/ask.js';
import { countOrders, pick, publicAddress, todo, without } from '../../work/poster/pick.js';
import { FROM_APP, PAPER, SCREEN } from '../../work/poster/strings.js';

// Versions 1 to 10 at level M in byte mode, made with OpenCV 5.1.0 and zxing-cpp: text, maker, mask, the squares row by row as hex.
const KNOWN = [
  ["தடை", 'opencv', 6, 'fe83fc15106eb6bb7455dba9aec13107faafe008009fb4bbc9e233af70419581adfd80767bfa50b0586bbaa2c5d77f2e8f5f04313feec00'],
  ['x'.repeat(15), 'zxing-cpp', 0, 'fe54bfc15dd06e8dabb745e5dbab22ec116107faaafe00cd00aa5b891ab19347dd22eaa72b2067974200e536a96a2e90deb2be73fc0049477f896af042111baa8fd5d0e87aeb696b041de2feb3a58'],
  ['x'.repeat(27), 'zxing-cpp', 2, 'fe61dbfc1181106eb2a8bb7581b5dba8f5aec17fd107faaaafe01da400be2b5be1abcedd57f009a148b548aa7a0d97ea7fadd79a9e9a0198a48a2e53597dc14edd60e009a16a5548a9720bff806bbc57f81f6a105caf19babb0ffdd72d092ead8ae504613dafefeb460'],
  ['x'.repeat(43), 'zxing-cpp', 2, 'fe6a9f3fc11892506ebac1abb75a06b5dbadfca2ec14c1ad07faaaaafe01c17a00be26db3e00bf6db0eec1d0acc11cac13c4f729fcc888ab070f1cceb2cc3b82493c2355cb4ce2a54fb0df8ac92cd9a820d3c1b32354ce83de5b0eff98d2cd3949793fba2edbfc804a6dc4ff95d0ead05d2c31cbae09efcdd49b0646ea3eb18904824a6cfec3cb9d0'],
  ["दवा का पत्ता जाँचें: https://example.com/app/", 'opencv', 4, 'feef2913fc1235d4506e878062bb751a0ca5dbae6e1b2ec169e5d907faaaaaafe01d0ca2008b8a34afcda7352bed20acb946b7028c02bc2ce4d3e823fc0d2698ad2c8281b97f96e3f7e22670862bb90c830bc811ec5be71e203f07aaab6e255a52ba0594dc811bbb4991e39dbdb68a9b2e3e8f2f47740bca07d4336f0a507436a88f6996caf9006af6fc63fa0ac0ebb04100a718ba8f9e9fedd3f1480a6e8c5b53e104d7168e2feeeef92b8'],
  ['x'.repeat(85), 'zxing-cpp', 0, 'fe5a51513fc15dda9a906e855a3a2bb7418d9d95dbafa75752ec10feaaa907faaaaaaafe0091aaaa00aa7dd55509580e15555353f94aaaa2f599faaaab29f0d55d5b41a1619d9e343fd28e8e2e498ca9a9b24784c54574525eb575537fc7eb2b22ff888e2e2b20644b131746a8e94545377e76aaaa2ff804aaaab0074cd55575fa3015555366ca6aaab2ef24daaaaf2c61edd5d543e3d5d9da367c82e8e82efa6f9a9ab29a9f5454fc00571757477f9a52b2eaf04f92e2d12baab1312fc5d242545872ea24aaa96f047deaa9e2fec77555a58'],
  ['x'.repeat(107), 'opencv', 2, 'fe0a57564bfc122c2fe6906eba2a3a74bb758af44635dba9ddff63aec174144e4107faaaaaaaafe01c0d153c00be0d2f8353e0017f76b0e8d0d6015f2bedc0a07043c5cda5c6b135048c0b6ea10e8f0d3067cabec426c6953c5c265ce0035049899e7ab0e8f1f2e77f2bed49696113c5c3fc1efc35fcfc58e44b0c4d6b312b72eacb1ed3153d1cffc9df834fc9846dd2b040d68f19df2d4cb33d4b6beffd6e0b8894ac905ec12e040fac8dbfaad4cd19a4953efceee3a9834acda7d2d6b040c2c898df2d4cf1924fd3efc9be63fa34fc807cac7b044ff8ecea72aad05513153d1cbad22f835fcdd7cb16b0946eb2d31f2e0d04e1be47dacfe8a359747d0'],
  ['x'.repeat(123), 'zxing-cpp', 2, 'fe55b8fca0bfc10d4905e9d06eb023aa7c6bb7561ca06ba5dbac67ff60c2ec150151e53107faaaaaaaaafe0118f453e700be343be3593e7cf44b2b06739f84815f29f37f9075253e531f3e7d38358b25a98026b0633a092bc1f29d376a044a46b33126a939960cb2409beb61ac3398c1591d8353781d65213e731de5adbc358b21a1ceb4b0633bfe339ff29ff791299c53e7110ad93ea359aa7454191b064793ffd8ff29ff780941493e6917a17e5a3591a5e213e4b069ba5ed5af729b96b0eef5e85d925e421b29f31a5e6e88ce539b8da271b2f43974a6210d3e5912fbb1d23591a4cbadacb069b91ea60b729b96e378d4d3e591e3637fe359fa0045eb1b06c7bf93a1af29eb705295c53e711baee53e358fa5d6381bb064faeafe5ef298d704e6c9c6b2c1fe9958160dcb8'],
  ['x'.repeat(153), 'opencv', 0, 'fe5beeb6ec23fc179f301de7906e81c0aa4644bb74c0e138a8d5dbad1d5fefea2ec133fbc5d9f107faaaaaaaaaafe00c0ab1eddf00aa01aefb3bb09041b45f4c880b4dd8524f51130e72616829ddfd2e26996c7bbb3c04c769f68880b41dfd24f91130ea99d482d5dfd2676806c39bb3c3c6465f49880b5bced54f09130ea9dbbc2dd8fd2035114c3beb3c4472c2f88a00b619da22d11b30fdb45b93ded7d2dfd6eefbb39fc4476ad448c9477ebf286b150eaf5156091cddf12dfceeffabbafc667e0d54088a37cf730353115af5285cac5ddd70ca26a749bba947076056d888a372ec30249115af2229fa8d9dd722a00376bfba946066cd5ca88a35ae53ca51915af026fb28dd6d725fd9db6bb9294481e645c89ca377a8be2510d5aec193ea8dcd97212fc87fbabefc006ca14480ac77f8ef12b131aaf04829f1eddf12bae144fb3bbfc5d216208c88772ea6c9315116e9049251c9dde22fef157afbba458'],
  ['x'.repeat(181), 'zxing-cpp', 2, 'fe61b3d608673fc119ab7e52a6906ea8750a1ca7cbb7566b207b0625dbaf1abbe8d612ec156a571d3e5107faaaaaaaaaaafe01735cc7a52c00be311b7f18253e547b16db26b8e8fecdb32721f0bed0a6050a3d5bc5cbb319deb501504ce7b544f02a0e8fdc573f32deabed7a265113e53c5e8b551743583505427a1bdb06b0e8f4d5362729f2bed03665897ee3c5c8f4d55675ab504c0922dd907f0e8c7932c27a832bed0266b892e53c5c0f65356258350480e211db86b2e8f7f4ac2f89f33ec916a1847650d1c3aec352b783cacc465d1f116b4c4ebf58dbfb1f6fec384314fbf57efc63ecb4894874acb6a650810e9040e084ec1dabfad4a598c12fbe53efc6389af615834ac2ea75ee906b040ef9ceea9a9f2d4c290c00abe03efc6fa1d5095d34acaa9762c1043040ec98f2bda952d4db1ac20f8e536fc22e9dd0dd836acaceb66c046b140e9b8e6bd69f354df0ac20f7a52efc0360bd3f1824fc806bf6d126b844ff9a462aa1f0aad05ae2c47d5bd1cbae2bbff5015fcdd69347402a0942ea3c7e8adeae090463292fe53dacfe86355d58347d0'],
];
const hex = m => { const bits = m.flat().join(''); return bits.padEnd(Math.ceil(bits.length / 4) * 4, '0').replace(/.{4}/g, b => parseInt(b, 2).toString(16)); };

KNOWN.forEach(([text, by, mask, want], i) => test(`QR version ${i + 1} is the same, square for square, as from ${by}`, () => {
  const m = qrMatrix(text, mask);
  assert.equal(m.length, (i + 1) * 4 + 17);
  assert.equal(hex(m), want);
}));
test('the best mask is one of the eight, and the choice is stable', () => {
  const m = hex(qrMatrix('https://example.com/app/'));
  assert.ok([0, 1, 2, 3, 4, 5, 6, 7].some(k => hex(qrMatrix('https://example.com/app/', k)) === m));
  assert.equal(hex(qrMatrix('https://example.com/app/')), m);
});
test('too long, empty and just fitting', () => {
  assert.equal(QR_BYTES, 213);
  assert.equal(qrMatrix('x'.repeat(213)).length, 57);
  for (const text of ['x'.repeat(214), 'क'.repeat(72), '']) assert.throws(() => qrMatrix(text), RangeError);
});
test('the SVG has a title, a quiet edge and no way in for markup', () => {
  const svg = qrSvg('https://example.com/', { label: '"><script>alert(1)</script>' });
  assert.match(svg, /^<svg [^>]*viewBox="0 0 33 33" role="img"/);
  assert.match(svg, /<title>&quot;&gt;&lt;script&gt;/);
  assert.ok(!svg.includes('<script') && !svg.includes('style='));
  assert.ok(/fill="#000" stroke="none" d="M4 4h7v1h-7z/.test(svg));
});

/* ---------- the poster ---------- */
const registry = JSON.parse(readFileSync(new URL('../../app/registry.json', import.meta.url), 'utf8'));
const entry = (over = {}) => ({ id: 'x', no: 'S.O. 1(E)', date: '2024-01-01', text: 'Alpha + Beta', ingredients: [{ name: 'alpha' }, { name: 'beta' }], match: 'exact', form: null, species: 'human', age_below: null, condition_text: null, status: 'prohibited', status_since: '2024-01-01', ...over });
const small = (...entries) => ({ entries, aliases: { alfa: 'alpha' } });

test('only orders in force go on the wall', () => {
  const all = ['prohibited', 'suspended', 'restricted', 'allowed_again', 'stayed', 'unknown'].map((status, i) => entry({ status, no: `S.O. ${i}(E)` }));
  assert.deepEqual(pick(small(...all), 'latest').map(i => i.status).sort(), ['prohibited', 'restricted', 'suspended']);
  const force = new Set(registry.entries.filter(e => ['prohibited', 'suspended', 'restricted'].includes(e.status)).map(e => `${e.no}|${e.date}`));
  assert.equal(countOrders(pick(registry, 'latest')), force.size);
});
test('newest first, by the day the present status began', () => {
  const since = pick(registry, 'latest').map(i => i.since);
  assert.deepEqual(since, [...since].sort().reverse());
});
test('animals and children are kept apart from the rest', () => {
  assert.ok(pick(registry, 'animals').length && pick(registry, 'animals').every(i => i.species === 'animal'));
  assert.ok(pick(registry, 'children').length && pick(registry, 'children').every(i => i.child && i.species !== 'animal'));
});
test('the question page and the poster name the same orders for children', () => {
  const passages = JSON.parse(readFileSync(new URL('../../work/ask/passages.json', import.meta.url), 'utf8')), set = list => [...new Set(list.map(x => `${x.no}|${x.date}`))].sort();
  for (const q of ['which orders are for children', 'बच्चों के लिए कौन से आदेश हैं']) assert.deepEqual(set(ask(q, registry, passages, null, null).rows), set(pick(registry, 'children')), q);
  assert.ok(set(pick(registry, 'children')).includes('G.S.R. 731(E)|1994-09-30'), 'the order says "for pediatric use" and gives no age');
});
test('the poster gives one number, and it is the number of orders on the sheet', () => {
  assert.equal(PAPER.en.shows, 'This sheet shows the {n} newest orders.'); assert.equal(PAPER.hi.shows, 'इस पन्ने पर {n} सबसे नए आदेश हैं।');
  const page = readFileSync(new URL('../../work/poster/poster.js', import.meta.url), 'utf8');
  assert.match(page, /'shows', \{ n: countOrders\(shown\) \}/, 'no second number beside it: the number of entries is not a number of orders');
});
test('one order with many medicines on the same terms is one item, on other terms it is two', () => {
  const one = pick(small(entry({ text: 'Alpha' }), entry({ text: 'Beta' }), entry({ text: 'Beta' }), entry({ text: 'Gamma', condition_text: 'Import only.' })), 'latest');
  assert.deepEqual(one.map(i => i.texts), [['Alpha', 'Beta'], ['Gamma']]);
  assert.equal(countOrders(one), 1);
});
test('the watch list follows other spellings and says what is missing', () => {
  const r = small(entry(), entry({ no: 'S.O. 2(E)', text: 'Gamma', ingredients: [{ name: 'gamma' }] }));
  assert.deepEqual(pick(r, 'watch', ['alfa']).map(i => i.no), ['S.O. 1(E)']);
  assert.deepEqual(without(r, ['alfa', 'delta']), ['delta']);
  assert.deepEqual(pick(r, 'watch', []), []);
});
test('"do not sell" stands only on an outright stop', () => {
  assert.deepEqual(todo(entry({ age: null, condition: null })), ['stop', {}]);
  assert.equal(todo({ status: 'prohibited', age: 12, condition: null })[0], 'stopAge');
  assert.equal(todo({ status: 'prohibited', age: null, condition: 'Import only.' })[0], 'stopLimit');
  assert.equal(todo({ status: 'suspended', age: null, condition: null })[0], 'hold');
  assert.deepEqual(todo({ status: 'restricted', age: 4, condition: 'Short.' }), ['cond', { cond: 'Short.' }]);
  assert.equal(todo({ status: 'restricted', age: null, condition: 'x'.repeat(300) })[0], 'condLong');
  assert.equal(todo({ status: 'restricted', age: null, condition: null })[0], 'condLong');
});
test('a local address gives no QR code', () => {
  for (const a of ['http://localhost:8776/app/', 'http://127.0.0.1:8776/app/', 'http://192.168.1.5/app/', 'http://10.0.0.2/app/', 'http://172.20.0.4/app/', 'http://100.100.1.2/app/', 'http://[::1]/app/', 'http://shop-pc/app/', 'http://shop.local/app/', 'file:///C:/app/', 'nonsense']) assert.equal(publicAddress(a), null, a);
  assert.equal(publicAddress('https://example.com/rok/app/?x=1#/order'), 'https://example.com/rok/app/');
  assert.equal(publicAddress('https://10.example.com/app/'), 'https://10.example.com/app/');
});
test('English and Hindi have the same lines, and no line says a word we do not use', () => {
  for (const d of [SCREEN, PAPER]) {
    assert.deepEqual(Object.keys(d.hi).sort(), Object.keys(d.en).sort());
    for (const k of Object.keys(d.en)) assert.deepEqual((d.hi[k].match(/\{\w+\}/g) ?? []).sort(), (d.en[k].match(/\{\w+\}/g) ?? []).sort(), k);
    assert.ok(!/\b(?:safe|allowed|approved)\b|!|सुरक्षित/i.test(JSON.stringify(d)));
  }
  assert.ok(Object.keys(FROM_APP).every(k => k in PAPER.en));
});
