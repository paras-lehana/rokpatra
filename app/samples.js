// Samples for "Read a pack or notice". Packs are drawings made for this app; notices are crops of real gazette pages.
const pack = (id, title, items, extra = {}) => ({ id, kind: 'pack', title, img: `img/pack-${id}.webp`, items, ...extra });
const one = (label, name, extra = {}) => ({ label, items: [{ name, strength: null }], ...extra });
export const SAMPLES = [
  pack('nime200', 'sNime200', [{ name: 'nimesulide', strength: '200 mg' }], { who: 'adult', form: 'tablet' }),
  pack('nimepara', 'sNimepara', [{ name: 'nimesulide', strength: '100 mg' }, { name: 'paracetamol', strength: '325 mg' }], { who: 'child', age: 8, form: 'tablet' }),
  pack('gpm', 'sGpm', [{ name: 'glimepiride', strength: '2 mg' }, { name: 'pioglitazone', strength: '15 mg' }, { name: 'metformin', strength: '1000 mg' }], { who: 'adult', form: 'tablet' }),
  pack('keto', 'sKeto', [{ name: 'ketoprofen', strength: '100 mg' }], { who: 'animal', form: 'injection' }),
  pack('cold', 'sCold', [{ name: 'chlorpheniramine', strength: '1 mg' }, { name: 'phenylephrine', strength: '2.5 mg' }, { name: 'paracetamol', strength: '125 mg' }], { who: 'child', age: 3, form: 'syrup' }),
  pack('para', 'sPara', [{ name: 'paracetamol', strength: '500 mg' }], { who: 'adult', form: 'tablet' }),
  { id: 'n2011', kind: 'notice', title: 'sN2011', img: 'img/notice-2011.webp', w: 500, h: 804, no: 'G.S.R. 82(E)', date: '2011-02-10',
    drugs: [one('Nimesulide', 'nimesulide', { who: 'child' }), one('Cisapride', 'cisapride'), one('Phenylpropanolamine', 'phenylpropanolamine'), one('Human placental extract', 'human placental extract'), one('Sibutramine', 'sibutramine'), one('R-Sibutramine', 'r-sibutramine')] },
  { id: 'n2023', kind: 'notice', title: 'sN2023', img: 'img/notice-2023.webp', w: 1030, h: 585, no: 'S.O. 3448(E)', date: '2023-07-31',
    drugs: [one('Ketoprofen', 'ketoprofen', { who: 'animal' }), one('Aceclofenac', 'aceclofenac', { who: 'animal' })] },
];
