// Every word on the screen, in one file. English and Hindi are complete. The rest are machine drafts and say so on the page;
// a missing line falls back to English. Order text itself is never translated: it is shown as printed.
import { did } from './steps.js';
export { unitName } from './engine.js';

export const LANGS = {
  en: { name: 'English' }, hi: { name: 'हिन्दी' },
  bn: { name: 'বাংলা', draft: true }, ta: { name: 'தமிழ்', draft: true }, te: { name: 'తెలుగు', draft: true }, mr: { name: 'मराठी', draft: true },
  gu: { name: 'ગુજરાતી', draft: true }, kn: { name: 'ಕನ್ನಡ', draft: true }, ml: { name: 'മലയാളം', draft: true }, pa: { name: 'ਪੰਜਾਬੀ', draft: true },
  or: { name: 'ଓଡ଼ିଆ', draft: true }, as: { name: 'অসমীয়া', draft: true },
};

export const S = {
en: {
  skip: 'Skip to the main part', navLabel: 'Main', language: 'Language', navCheck: 'Check', navChanges: 'What changed', navHow: 'How we know', draft: '',
  h1: 'Check a medicine strip', lede: 'Type every ingredient printed on the pack. We look for a gazette order against it.',
  qLabel: 'Ingredients, as printed', speak: 'Speak the names', add: 'Add', sugLabel: 'Names in our orders',
  stripLabel: 'Your strip', stripHint: 'Names you add sit here. Compare each one with the pack.', noStrength: 'add strength',
  editName: 'Edit {drug}', removeName: 'Remove {drug}', oddName: '{drug} is not in our name list. Compare the spelling with the pack.', didYouMean: 'Use {drug}',
  who: 'Who is it for?', adult: 'Adult', child: 'Child', animal: 'Animal', person: 'A person', ageLabel: 'Age in years', childAge: 'Child, {n} years',
  go: 'Check this strip', needOne: 'Type at least one ingredient first.', needAge: 'Type the child\'s age, from 0 to 17.',
  read: 'Read a pack or notice', readSub: 'Pick a sample. You confirm the names before anything is checked.',
  readNote: 'The packs are drawings, not real brands. Their text is already typed out: this page cannot read a new photo.',
  sNime200: 'Painkiller, 200 mg', sNimepara: 'Fever tablet, child of 8', sGpm: 'Three-in-one diabetes tablet', sKeto: 'Cattle injection', sCold: 'Cold syrup, child of 3', sPara: 'Plain fever tablet', sN2011: 'A scanned notice, 2011', sN2023: 'A notice on animal medicines, 2023',
  packReads: 'The pack says', packUse: 'Yes, use these names', noticePick: 'Pick a medicine this notice names', noticeAlt: 'Part of notice {no} of {date}', fNo: 'Number', fDate: 'Date',
  close: 'Close', save: 'Save', editTitle: 'Correct this ingredient', nameLabel: 'Name on the pack', strengthLabel: 'Strength', unitLabel: 'Unit',
  vTitle: 'Speak the names', vSay: 'Say the ingredient names as printed, slowly.', vListening: 'Listening', vConfirm: 'Which names are printed on the pack?', vHeard: 'We heard: {word}', vUse: 'Put these on the strip', vAgain: 'Try again', vPick: 'Choose at least one name, or type the names.',
  vNothing: 'No medicine name was caught.', vNoNet: 'Speech needs a network on this phone. Please type the names.', vNoMic: 'The microphone is blocked for this page. Please type the names.', vPrivacy: 'Your browser may send the sound to its own speech service. We never receive it.',
  w_prohibited: 'Prohibited', w_suspended: 'Suspended', w_restricted: 'Restricted', w_depends: 'Depends', w_similar: 'Almost a match', w_lifted: 'Order lifted', w_stayed: 'Order on hold', w_unknown: 'Not settled', w_person: 'Needs a person', w_twice: 'Two orders', w_many: 'Several medicines', s_many: '{no} of {date} names {n} medicines. Open the one on your pack.', w_notfound: 'Not found', w_more: 'Name not known', w_restored: 'Ban restored', w_noted: 'Noted', now: 'Today: {word}',
  s_prohibited: '{drug} matches an order that stops its making, sale and distribution: {no} of {date}.',
  s_suspended: '{drug} matches an order that suspends it: {no} of {date}.',
  s_restricted: '{no} of {date} puts a condition on {drug}. Read the condition before you sell or give it.',
  s_lifted: '{no} of {date} was an order against {drug}. It was later withdrawn or set aside. This does not clear the medicine.',
  s_stayed: '{no} of {date} stopped {drug}, and a court has put that order on hold. Ask a pharmacist or drug inspector.',
  s_unknown: '{no} of {date} is an order against {drug}. Where it stands today is not settled. Ask a pharmacist or drug inspector.',
  s_depends: 'An order names {drug}. Whether it covers this pack depends on the answer below.',
  s_outside: 'Orders name this medicine, but their conditions do not fit what you entered. Compare them with the pack. This does not clear the medicine.',
  s_similar: 'No order matches this exact set. An order in force covers a product that is almost the same. Show both to a pharmacist.',
  s_person: '{no} covers a whole class of medicines, not one name. A pharmacist or drug inspector has to decide if this pack belongs to it.',
  s_importOnly: '{no} of {date} stops import only: {text}. A pharmacist or drug inspector has to decide if this pack is covered.',
  s_import: '{drug} matches an order that stops its import: {no} of {date}. The order says nothing about making or selling it in India.',
  s_use: '{no} covers {drug} for some uses only, or leaves some uses out. A pharmacist or drug inspector has to decide if it covers this pack.',
  s_form: '{no} covers {drug} in one kind of form only: {form}. A pharmacist or drug inspector has to decide if this pack is of that kind.',
  s_kind: '{no} covers one kind of this test only. A pharmacist or drug inspector has to decide if this pack is of that kind.',
  s_group: '{drug}: the name of a group, not of a medicine. Type every name printed on the pack.', n_group: '{no} of {date} covers whole groups of medicines.', n_sale: 'On that day only making was stopped; sale and distribution stopped on {date}.',
  s_then: '{no} of {date}: {did}.', s_after: 'After that: {steps}.',
  m_strength: 'The conditions name only certain strengths, and the one you entered is not among them.', m_form: 'The conditions name another form than the one you entered.', m_age: 'The conditions name adults only.',
  n_strength: 'Orders that name it in other strengths only: {list}.', n_form: 'Orders that name it in another form only: {list}.', n_age: 'Orders that name it for another age only: {list}.', n_species: 'Orders that name it for another kind of patient only: {list}.',
  named: 'What the orders name', notNamed: 'What you entered is not named there, which is not a statement about your product.',
  s_twice: '{no} was used in more than one year. Pick the order you mean.',
  s_more: '{drug} is not in our orders or our name list, so we cannot answer yet.',
  s_notfound: 'No order found against this in the {n} orders we have read, up to {date}. This does not clear the medicine.',
  s_nonumber: 'This number is not among the {n} orders we have read, up to {date}.',
  o_prohibited: '{drug} is prohibited by {no} of {date}.', o_import: '{no} of {date} stops the import of {drug}.', uImport: 'Import only', o_suspended: '{drug} is suspended by {no} of {date}.', o_restricted: '{no} of {date} puts a condition on {drug}.',
  o_lifted: '{no} of {date} was an order against {drug}. It was withdrawn or set aside on {since}. This does not clear the medicine.', o_stayed: 'A court has put {no} of {date} on hold. It is about {drug}.', o_unknown: '{no} of {date} is an order against {drug}. Where it stands today is not settled.',
  d_swapped: 'Yours has {yours}; the order has {order}.', d_added: 'Yours also has {yours}.', d_missing: 'The order also has {order}.',
  mentions: 'Stopped combinations that include this name: {n}. Enter every ingredient on the pack.',
  safety: 'Do not stop or change a medicine on your own. Show this to your doctor or pharmacist.',
  readAloud: 'Read aloud', stopRead: 'Stop reading', noVoice: 'This phone has no {lang} voice installed.',
  change: 'Change', again: 'Check another strip', oneMore: 'Look at the pack and answer', answer: 'Answer', checkName: 'Check the name', checkNameT: 'Compare the spelling with the pack. Type the ingredients, not the brand name.',
  qSpecies: 'Is it for a person or an animal?', qAge: 'Who takes it?', qStrength: 'How much {drug} is printed on the pack?', qForm: 'What form is it?',
  qFood: 'Does this animal give food, such as milk, eggs or meat?', foodYes: 'Yes: cattle, buffalo, goat, pig, poultry or fish', foodNo: 'No, another animal',
  qThisForm: 'The order names this form: {form}. What does the pack say?', formYes: 'The pack says: {form}', formNo: 'It does not say that', formElse: 'If you cannot tell, show the pack and this order to a pharmacist.',
  fDispersible: 'Dispersible tablet', fNotDispersible: 'Tablet, not dispersible', fOintment: 'Ointment', fOnlyCream: 'Cream', fSpray: 'Spray', coatYes: 'Enteric coated', coatNo: 'Not enteric coated', animalOther: 'Animal that does not give food',
  fTablet: 'Tablet', fTabletSR: 'SR or ER tablet', fCapsule: 'Capsule', fLiquid: 'Syrup or liquid', fInjection: 'Injection', fCream: 'Cream or ointment', fDrops: 'Drops', fKit: 'Kit',
  cond: 'What the order covers', cStrength: 'Strength', cForm: 'Form', cUse: 'For', cAge: 'Age', cSet: 'Ingredients', cCond: 'Condition', uHuman: 'People', uAnimal: 'Animals', uBoth: 'People and animals', uFood: 'Animals that give food', ageUnder: 'Below {n} years', above: 'above {n}', below: 'below {n}',
  setExact: 'Exactly this set, nothing more or less', setContains: 'Any product that contains it', setWithOther: 'Only when mixed with another medicine', asPrinted: 'As printed in the order',
  changed: 'What changed', rbText: 'Read by code from the text inside the PDF.', rbPatram: 'Read from the page image by Patram 1.5.', rbAi: 'Read from the page picture by an AI reader.', qOnce: '{no} of {date} was read once and waits for a second reading.', rbPending: 'Read once from the scan.', rbList: 'Taken from the regulator\'s own list.', rbCourt: 'What a court did, as this source reports it.', inReview: 'Waiting for a second check',
  proof: 'The gazette page', zoom: 'Open the page picture larger', proofAlt: 'Picture of {no} of {date}', noProof: 'We have no picture of this page yet. Open the order itself.', page: 'page {n}', openPdf: 'Open the official file', openQ: 'Not settled yet',
  otherOrders: 'Other orders on this medicine ({n})', dataUpTo: 'Our data runs up to {date}. A newer order may exist.',
  chSub: 'Orders and court decisions, newest first, up to {date}.', chFilter: 'Show orders for', fAll: 'All', fHuman: 'People', fAnimal: 'Animals', nItems: 'Show {n} medicines', older: 'Show older', chNone: 'No orders here yet.',
  fresh: 'Data up to {date}, {n} entries.', offReady: 'Saved on this phone, works without a network.', loading: 'Loading the orders.', noData: 'The orders could not be loaded. Connect once and open this page again.', newData: 'Newer data is ready.', reload: 'Load it',
  footPrivate: 'What you type stays on this phone. No account, no tracking.', footWho: 'An independent project. Not a government website.', howOnly: '',
  howLede: 'Every line comes from a printed order, a regulator\'s list or a report of a court decision. Code compares, decides and keeps the dates. Nothing here is a model\'s opinion about a medicine.',
  h1Title: 'How a page becomes an answer', h1a: 'Newer gazettes carry clean text inside the PDF, and code reads that text. Older ones are only pictures of paper. Patram 1.5 reads the picture and fills in eight fields: number, dates, section, action, medicines, scope and the earlier orders it changes.', h1b: 'It reads the same picture a second time in a different way: it copies the order word for word, and code picks out the same eight fields.', h1c: 'Code compares the two readings, field by field.',
  hsTitle: 'Where the lines on this phone come from', hsText: 'Orders read by code from the PDF text', hsList: 'Orders taken from the regulator\'s lists', hsAi: 'Orders an AI reader read from the page picture', hsCourt: 'What courts did, as the source reports it', hsPatram: 'Scanned orders read by Patram 1.5', hsPending: 'Scanned orders read once, waiting for a second reading', h1d: 'Each order joins a dated chain with later withdrawals and court decisions. The status you see is worked out from that chain.',
  h2Title: 'What happens to each value', oAccept: 'Accept', oAcceptT: 'On a scan, both readings agree and the value has the right form. Clean text inside a PDF is read once, by code.', oReview: 'Review', oReviewT: 'The readings differ, the model was unsure, or there is only one reading so far. The value waits for a person and is marked on the page.', oAbstain: 'Abstain', oAbstainT: 'The page does not say it, or it could not be read. We leave it blank and do not guess.',
  h3Title: 'Why read the picture at all', h3a: 'Many old gazettes are scans. Some carry hidden text that a computer once guessed, and it can be wrong. This is the 2009 order on one medicine.', h3Page: 'What the page shows', h3Text: 'What the PDF\'s hidden text says', h3Alt: 'Printed line from the gazette: 60. Rimonabant.', h3b: 'The page says Rimonabant. In the line that bans it, the hidden text says Rirnonabant. Recent gazettes have clean text, and there plain code reads them just as well.',
  h4Title: 'What this cannot do', l1: 'It does not know every order. A medicine that is not found here is not cleared by us.', l2: 'It does not know brand names. Type what is printed under the brand.', l3: 'It does not check quality, expiry or fake packs, or whether a combination was ever licensed.', l4: 'It cannot read a new photo on the phone. The reading is done beforehand on a computer.', l5: 'No pharmacist or lawyer has checked the whole data set.', l6: 'It never gives advice on treatment. For that, ask a doctor, a pharmacist or a vet.',
  h5Title: 'The data on this phone', dUpTo: 'Orders up to', dBuilt: 'Built on', dOrders: 'Entries', dReview: 'With a line waiting for a check', dSources: 'Orders read', dVersion: 'Version', dProofs: 'Gazette pages saved', saveProofs: 'Save all gazette pages ({mb} MB)', nOfM: '{n} of {m}',
  draftGap: 'Newer lines are still in English.',
  vLang: 'Language you speak', vNone: 'None of these', vEach: 'Choose for every word we heard: a name, or “None of these”.', vOther: 'Or it was: {word}', vMore: 'More names that sound alike ({n})',
  vLeft: 'Not understood as a medicine: {words}. If it is printed on the pack, type it.', vNoLang: 'This phone cannot listen in {lang}, or not without a network. Choose another language or type the names.',
  vNoService: 'This phone has no speech service. Please type the names.', vNoDevice: 'No microphone was found. Please type the names.', vStopped: 'Listening has stopped.', vError: 'Listening did not work. Try again, or type the names.',
  vOnPhone: 'The sound stays on this phone.', vPhoneNet: 'The speech service of your phone may send the sound over the network. We never receive it.',
  vSrv: 'Let Shrutam-2 listen', vSrvNote: 'Shrutam-2 runs on the server {host}. Your sound is sent there and written down as words.', vRec: 'Recording. Say the names, then press the button.', vSend: 'Stop and send', vSending: 'Shrutam-2 is writing down the words.', vBy: 'Written down by Shrutam-2 on {host}', vSrvFail: 'The server could not write this down. Try again, or type the names.',
  noVoiceT: 'This phone has no {lang} voice, so the answer is not read aloud. It is written here in full.', clipsOnly: 'The recorded voice gives only the result. The names, numbers and dates are written here.', readBroke: 'The reading broke off. The whole answer is written here.',
  voiceAway: 'This browser reads aloud through a speech service on the internet. The text of the answer would be sent there.', voiceAnyway: 'Read it aloud anyway',
  oddText: 'We find no ingredient in “{text}”. Type a name, for example nimesulide 200 mg, or empty this box.', tooLong: 'This list is too long for one check, so nothing was checked.', broke: 'The check did not finish, so there is no answer. Open this page again.',
  packCode: 'Pack code', pcTitle: 'Use the code on the pack', pcScan: 'Scan it with the camera', pcStop: 'Stop the camera', pcHold: 'Hold the code in the middle of the picture.', pcPaste: 'Text of the code', pcRead: 'Read this text', pcEmpty: 'Paste the text of the code first.',
  pcCompare: 'Compare with the pack. Is every ingredient here? Take the tick away where the pack says something else.', pcNoStrength: 'no strength in the code', pcUse: 'The pack says the same. Check it', pcKeep: 'Keep at least one name, or type the names yourself.', pcAlso: 'Also in the code', pcBrand: 'Brand', pcBatch: 'Batch', pcMade: 'Made', pcExpires: 'Expires', pcMaker: 'Maker', pcRaw: 'The code says',
  pcLink: 'This code holds only a web address: {host}. We did not open it. Type the names printed on the pack.', pcHost: 'The code also holds a web address: {host}. We did not open it.', pcUnknown: 'We found no medicine name in this code. Type the names printed on the pack.',
  pcUnavailable: 'A code cannot be scanned with the camera here. If you have its text, paste it.', pcBlocked: 'The camera is blocked for this page. Paste the text of the code, or type the names.', pcNoCamera: 'No camera could be opened. Paste the text of the code, or type the names.', pcNothing: 'No code was read. Try again in more light, or type the names.',
  watch: 'Watch list', watchN: 'Watch list ({n})', wNews: 'On your watch list, changed since you last looked: {n}', wShow: 'Show', wSub: 'We compare these names with the orders on this phone, up to {date}. The list stays on this phone.', wName: 'Ingredient to watch', wEmpty: 'Add an ingredient. When a newer order or decision changes it, the first page says so.',
  wChanged: 'Changed since you last looked', wUpTo: 'You have seen the orders up to {date}.', wNothing: 'No order or decision dated after {date} changes your names.', wSeen: 'Mark as seen', wRest: 'Show {n} more', wHits: 'Orders that name it: {n}', wLast: 'Last change {date}', wDrop: 'Take {name} off the list', wHave: '{name} is already on the list.', wNoStore: 'This browser does not let the page keep a list.', wAdd: 'Add to watch list', wOn: 'On your watch list',
  rdOpen: 'Read a gazette page', rdTitle: 'Read a gazette page', rdCache: 'This server replays saved readings of Patram 1.5. It knows a page only when you give it exactly the picture file that was read. A new photo gets no answer.', rdPatram: 'Patram 1.5 on this server reads the page twice, in two ways, and code compares both. This can take a few minutes.',
  rdSent: 'The picture is sent to {host}. What is read here does not change the orders on your phone.', rdPick: 'Choose page pictures', rdPhoto: 'Take a photo', rdLimits: 'PNG or JPEG, up to 6 pages of one order, 12 MB together.', rdKnown: 'Pages this server has read', rdTooMany: 'That is more than 6 pages or 12 MB.', rdType: 'Only PNG and JPEG pictures can be read.',
  rdQueued: 'Waiting: another page is being read.', rdRunning: 'Reading the page.', rdUnknown: 'No answer for this page', rdUnknownT: 'We have no saved reading of exactly this page, so we say nothing about it. A new page needs Patram 1.5 on a graphics card.', rdError: 'The page could not be read', rdErrorT: 'Nothing is said about it.', rdGone: 'The server did not answer. Try again.', rdNone: 'There is no page reader here. It works only when this app is opened from a RokPatra server.',
  rdSaved: 'A saved reading by Patram 1.5, played back.', rdNow: 'Read by Patram 1.5 on this server in {n} seconds.', rdFixture: 'Made-up test data, not a reading of this page.', rdPage: 'Page {n} of {m}', rdLarger: 'Larger', rdSmaller: 'Smaller',
  rdAccept: 'Accepted', rdReview: 'Sent to a person', rdAbstain: 'Left unanswered', rdNoneHere: 'No field.', rdA: 'First reading', rdB: 'Second reading', rdNotStated: 'The page does not give this.', rdNothing: 'Nothing read', rdLeft: 'We leave this open. Look at the page.', rdMissing: 'The server gave nothing for this field.',
  f_notification_no: 'Number', f_order_date: 'Date of the order', f_publication_date: 'Printed on', f_legal_section: 'Section of the law', f_action: 'What it does', f_drugs: 'Medicines', f_scope: 'Limited to', f_acts_on: 'Earlier orders it changes',
  a_prohibit: 'Prohibits', a_suspend: 'Suspends', a_restrict: 'Puts a condition', a_revoke: 'Takes back an earlier order', a_amend: 'Changes an earlier order', a_correct: 'Corrects a printing mistake', a_draft: 'Only a draft', a_none: 'Not about stopping a medicine',
  y_limit_words: 'The order has words that limit it, and they are missing here.', y_only_one_act: 'The order stops only some of making, selling and sending out.', y_strength_not_placed: 'A strength is printed that was not given to an ingredient.', y_list_has_a_gap: 'An entry of the list seems to be missing.', y_not_copied: 'The first reading gives words that the second did not copy.', y_other_words: 'The order also has words that speak of something else.', y_should_be_there: 'An order of this kind has this, and none was read.', y_start_not_copied: 'The start of the order was not copied, so an earlier order may be missing.', y_weekday_differs: 'The weekday printed on the page does not fit the date.', y_days_apart: 'The order and its publication are more than 60 days apart.',
  y_own_number_given: 'The first reading gave this order\'s own number, or the next one, as an earlier order.', y_not_in_the_order: 'An earlier order is named on the page, but not in the words that give the order.', y_ocr_lacks_number: 'The page can show the next order\'s number too, and ordinary OCR does not confirm this one.',
  y_words_left: 'The order has words that neither the drugs nor the limit show.', y_scope_of_some: 'The limit is printed with some entries of the list only.', y_one_or_two: 'These may be separate drugs and not one combination.', y_order_not_seen: 'The copied words hold no order. It may be on another page.', y_line_left_out: 'A line of the order is partly in Hindi and was not used.', y_number_left_out: 'The copied words name another order that was not given.', y_ocr_shows_more: 'Ordinary OCR of the page shows something else, or something more.',
  y_not_stated: 'Both readings say that the page does not give this.', y_readings_agree: 'Both readings say the same.', y_hindi_agrees: 'The Hindi half of the page says the same.', y_hindi_is_next: 'The Hindi here belongs to the next order.', y_no_second_witness: 'There is no Hindi number or date on the page to compare with.', y_no_token_probability: 'How sure the model was is not known, so that was not checked.', y_series_filled: 'The missing series (G.S.R. or S.O.) was taken from another reading.', y_damaged: 'The page or a reading is marked as unreadable here.', y_not_an_order: 'No order number was read, so this may not be a gazette order.', y_page_not_readable: 'Both readings are empty, and nothing shows that the page could be read.', y_no_operative_text: 'The part that gives the order is not on these pages.', y_ban_without_drug: 'The order stops something, but no medicine could be read.', y_no_reading: 'One of the two readings is missing.', y_cut_off: 'An answer was cut off here.', y_not_answered: 'The first reading left this out.', y_bad_form: 'The value does not have the right form.', y_dates_out_of_order: 'The dates are in an order that cannot be.', y_readings_differ: 'The two readings do not say the same.', y_earlier_order_left_out: 'One reading names an earlier order that the other left out.', y_hindi_differs: 'The Hindi half of the page says something else.', y_low_probability: 'The model was not sure enough.',
  readNoteSrv: 'The packs are drawings, not real brands. Their text is already typed out. A photo of a pack cannot be read here.', l4Srv: 'The phone itself cannot read a photo. This server can read a gazette page, not a pack.',
  more: 'More', rStock: 'Stock check', rOrders: 'Orders', rAsk: 'Ask', rRegistry: 'Registry', rPoster: 'Poster',
},
hi: {
  skip: 'मुख्य भाग पर जाएँ', navLabel: 'मुख्य', language: 'भाषा', navCheck: 'जाँचें', navChanges: 'क्या बदला', navHow: 'हमें कैसे पता', draft: '',
  h1: 'दवा का पत्ता जाँचें', lede: 'पैक पर छपा हर घटक लिखें। हम देखेंगे कि राजपत्र में उसके ख़िलाफ़ कोई आदेश है या नहीं।',
  qLabel: 'घटक, जैसे पैक पर छपे हैं', speak: 'नाम बोलें', add: 'जोड़ें', sugLabel: 'हमारे आदेशों में मौजूद नाम',
  stripLabel: 'आपका पत्ता', stripHint: 'जोड़े गए नाम यहाँ दिखेंगे। हर नाम पैक से मिलाएँ।', noStrength: 'मात्रा जोड़ें',
  editName: '{drug} बदलें', removeName: '{drug} हटाएँ', oddName: '{drug} हमारी नाम सूची में नहीं है। वर्तनी पैक से मिलाएँ।', didYouMean: '{drug} चुनें',
  who: 'दवा किसके लिए है?', adult: 'वयस्क', child: 'बच्चा', animal: 'पशु', person: 'इंसान', ageLabel: 'उम्र, साल में', childAge: 'बच्चा, {n} साल',
  go: 'यह पत्ता जाँचें', needOne: 'पहले कम से कम एक घटक लिखें।', needAge: 'बच्चे की उम्र लिखें, 0 से 17 तक।',
  read: 'पैक या सूचना पढ़ें', readSub: 'एक नमूना चुनें। जाँच से पहले नामों की पुष्टि आप करेंगे।',
  readNote: 'ये पैक चित्र हैं, असली ब्रांड नहीं। इनका पाठ पहले से लिखा हुआ है: यह पेज नई फ़ोटो नहीं पढ़ सकता।',
  sNime200: 'दर्द की गोली, 200 mg', sNimepara: 'बुखार की गोली, 8 साल का बच्चा', sGpm: 'शुगर की तीन-इन-वन गोली', sKeto: 'मवेशी का इंजेक्शन', sCold: 'सर्दी का सिरप, 3 साल का बच्चा', sPara: 'बुखार की सादी गोली', sN2011: 'स्कैन की हुई सूचना, 2011', sN2023: 'पशु दवाओं की सूचना, 2023',
  packReads: 'पैक पर लिखा है', packUse: 'हाँ, यही नाम लें', noticePick: 'इस सूचना में लिखी एक दवा चुनें', noticeAlt: '{date} की सूचना {no} का हिस्सा', fNo: 'संख्या', fDate: 'तारीख़',
  close: 'बंद करें', save: 'सहेजें', editTitle: 'यह घटक सुधारें', nameLabel: 'पैक पर छपा नाम', strengthLabel: 'मात्रा', unitLabel: 'इकाई',
  vTitle: 'नाम बोलें', vSay: 'घटकों के नाम जैसे छपे हैं, धीरे-धीरे बोलें।', vListening: 'सुन रहे हैं', vConfirm: 'जो नाम पैक पर छपे हैं, उन पर निशान लगाएँ', vHeard: 'हमने सुना: {word}', vUse: 'इन्हें पत्ते में जोड़ें', vAgain: 'फिर से बोलें', vPick: 'कम से कम एक नाम पर निशान लगाएँ।',
  vNothing: 'दवा का कोई नाम समझ नहीं आया।', vNoNet: 'इस फ़ोन पर बोलकर लिखने के लिए नेटवर्क चाहिए। कृपया नाम टाइप करें।', vNoMic: 'इस पेज के लिए माइक बंद है। कृपया नाम टाइप करें।', vPrivacy: 'आपका ब्राउज़र आवाज़ अपनी सेवा को भेज सकता है। वह हम तक कभी नहीं आती।',
  w_prohibited: 'प्रतिबंधित', w_suspended: 'निलंबित', w_restricted: 'शर्त लागू', w_depends: 'निर्भर करता है', w_similar: 'लगभग मेल', w_lifted: 'रोक हटी', w_stayed: 'आदेश स्थगित', w_unknown: 'तय नहीं', w_person: 'जानकार से पूछें', w_twice: 'दो आदेश', w_many: 'एक आदेश, कई दवाएँ', s_many: '{date} के {no} में {n} दवाएँ हैं। जो आपके पैक पर है, उसे खोलें।', w_notfound: 'नहीं मिला', w_more: 'नाम पहचाना नहीं', w_restored: 'रोक फिर लागू', w_noted: 'दर्ज', now: 'आज: {word}',
  s_prohibited: '{drug} उस आदेश से मेल खाती है जो इसे बनाने, बेचने और बाँटने पर रोक लगाता है: {date} का {no}।',
  s_suspended: '{drug} उस आदेश से मेल खाती है जिसने इसे निलंबित किया है: {date} का {no}।',
  s_restricted: '{date} का {no} {drug} पर एक शर्त लगाता है। बेचने या देने से पहले शर्त पढ़ें।',
  s_lifted: '{date} का {no} {drug} के ख़िलाफ़ आदेश था। वह बाद में वापस लिया गया या रद्द हुआ। इससे दवा को हरी झंडी नहीं मिलती।',
  s_stayed: '{date} के {no} ने {drug} पर रोक लगाई थी, पर अदालत ने उस आदेश को फ़िलहाल स्थगित किया है। फ़ार्मासिस्ट या औषधि निरीक्षक से पूछें।',
  s_unknown: '{date} का {no} {drug} के ख़िलाफ़ आदेश है। आज उसकी स्थिति तय नहीं है। फ़ार्मासिस्ट या औषधि निरीक्षक से पूछें।',
  s_depends: 'एक आदेश में {drug} का नाम है। वह इस पैक पर लागू है या नहीं, यह नीचे के जवाब पर निर्भर है।',
  s_outside: 'इस दवा पर आदेश हैं, पर उनकी शर्तें आपकी दी जानकारी से मेल नहीं खातीं। उन्हें पैक से मिलाएँ। इससे दवा को हरी झंडी नहीं मिलती।',
  s_similar: 'ठीक इसी मेल पर कोई आदेश नहीं मिला। पर लगभग ऐसी ही एक दवा पर आदेश लागू है। दोनों फ़ार्मासिस्ट को दिखाएँ।',
  s_person: '{no} किसी एक नाम पर नहीं, दवाओं के पूरे वर्ग पर है। यह पैक उसमें आता है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।',
  s_importOnly: '{date} का {no} सिर्फ़ आयात पर रोक लगाता है: {text}। यह पैक उसमें आता है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।',
  s_import: '{drug} उस आदेश से मेल खाती है जो इसके आयात पर रोक लगाता है: {date} का {no}। भारत में बनाने या बेचने के बारे में यह आदेश कुछ नहीं कहता।',
  s_use: '{no} {drug} के कुछ ही इस्तेमाल पर है, या कुछ इस्तेमाल छोड़ देता है। यह पैक उसमें आता है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।',
  s_form: '{no} {drug} के एक ही रूप पर है: {form}। यह पैक उस रूप का है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।',
  s_kind: '{no} इस टेस्ट की एक ही क़िस्म पर है। यह पैक उस क़िस्म का है या नहीं, यह फ़ार्मासिस्ट या औषधि निरीक्षक ही तय करेंगे।',
  s_group: '{drug}: यह वर्ग का नाम है, दवा का नहीं। पैक पर छपे सभी नाम लिखें।', n_group: '{date} का {no} दवाओं के पूरे वर्गों पर है।', n_sale: 'उस दिन सिर्फ़ बनाना बंद था; बिक्री और वितरण {date} से बंद हुए।',
  s_then: '{date} का {no}: {did}।', s_after: 'इसके बाद: {steps}।',
  m_strength: 'शर्तों में कुछ ही मात्राओं का नाम है, और आपकी लिखी मात्रा उनमें नहीं है।', m_form: 'शर्तों में किसी दूसरे रूप का नाम है, आपके बताए रूप का नहीं।', m_age: 'शर्तों में सिर्फ़ वयस्कों का नाम है।',
  n_strength: 'इन आदेशों में इसकी दूसरी मात्राओं का ही नाम है: {list}।', n_form: 'इन आदेशों में इसके दूसरे रूप का ही नाम है: {list}।', n_age: 'इन आदेशों में इसका नाम दूसरी उम्र के लिए ही है: {list}।', n_species: 'इन आदेशों में इसका नाम दूसरी तरह के मरीज़ (इंसान या पशु) के लिए ही है: {list}।',
  named: 'आदेशों में क्या लिखा है', notNamed: 'आपने जो लिखा उसका नाम वहाँ नहीं है। यह आपकी दवा के बारे में कोई राय नहीं है।',
  s_twice: '{no} संख्या एक से ज़्यादा सालों में इस्तेमाल हुई है। सही आदेश चुनें।',
  s_more: '{drug} हमारे आदेशों या नाम सूची में नहीं है, इसलिए अभी जवाब नहीं दे सकते।',
  s_notfound: '{date} तक हमारे पढ़े {n} आदेशों में इसके ख़िलाफ़ कोई आदेश नहीं मिला। इससे दवा को हरी झंडी नहीं मिलती।',
  s_nonumber: '{date} तक हमारे पढ़े {n} आदेशों में यह संख्या नहीं है।',
  o_prohibited: '{date} के {no} से {drug} प्रतिबंधित है।', o_import: '{date} के {no} से {drug} का आयात प्रतिबंधित है।', uImport: 'सिर्फ़ आयात पर', o_suspended: '{date} के {no} से {drug} निलंबित है।', o_restricted: '{date} का {no} {drug} पर एक शर्त लगाता है।',
  o_lifted: '{date} का {no} {drug} के ख़िलाफ़ आदेश था। वह {since} को वापस लिया गया या रद्द हुआ। इससे दवा को हरी झंडी नहीं मिलती।', o_stayed: 'अदालत ने {date} के {no} को स्थगित किया है। यह {drug} के बारे में है।', o_unknown: '{date} का {no} {drug} के ख़िलाफ़ आदेश है। आज उसकी स्थिति तय नहीं है।',
  d_swapped: 'आपकी दवा में {yours} है; आदेश में {order} है।', d_added: 'आपकी दवा में {yours} भी है।', d_missing: 'आदेश में {order} भी है।',
  mentions: 'जिन रोके गए मेलों में यह नाम है, उनकी गिनती: {n}। पैक का हर घटक लिखें।',
  safety: 'कोई दवा अपने आप बंद न करें और न बदलें। यह अपने डॉक्टर या फ़ार्मासिस्ट को दिखाएँ।',
  readAloud: 'बोलकर सुनाएँ', stopRead: 'सुनाना रोकें', noVoice: 'इस फ़ोन में {lang} की आवाज़ नहीं है।',
  change: 'बदलें', again: 'दूसरा पत्ता जाँचें', oneMore: 'पैक देखकर जवाब दें', answer: 'जवाब दें', checkName: 'नाम जाँचें', checkNameT: 'वर्तनी पैक से मिलाएँ। ब्रांड का नाम नहीं, घटकों के नाम लिखें।',
  qSpecies: 'दवा इंसान के लिए है या पशु के लिए?', qAge: 'दवा कौन लेगा?', qStrength: 'पैक पर {drug} की कितनी मात्रा छपी है?', qForm: 'दवा किस रूप में है?',
  qFood: 'क्या इस पशु से दूध, अंडे या मांस जैसी खाने की चीज़ें मिलती हैं?', foodYes: 'हाँ: गाय, भैंस, बकरी, सुअर, मुर्गी या मछली', foodNo: 'नहीं, कोई और पशु',
  qThisForm: 'आदेश में इस रूप का नाम है: {form}। पैक पर क्या लिखा है?', formYes: 'पैक पर लिखा है: {form}', formNo: 'ऐसा नहीं लिखा है', formElse: 'समझ न आए तो पैक और यह आदेश फ़ार्मासिस्ट को दिखाएँ।',
  fDispersible: 'पानी में घुलने वाली गोली (dispersible)', fNotDispersible: 'गोली, dispersible नहीं', fOintment: 'मलहम', fOnlyCream: 'क्रीम', fSpray: 'स्प्रे', coatYes: 'Enteric coated', coatNo: 'Enteric coated नहीं', animalOther: 'पशु, जिससे खाने की चीज़ें नहीं मिलतीं',
  fTablet: 'गोली', fTabletSR: 'SR या ER गोली', fCapsule: 'कैप्सूल', fLiquid: 'सिरप या घोल', fInjection: 'इंजेक्शन', fCream: 'क्रीम या मरहम', fDrops: 'ड्रॉप', fKit: 'किट',
  cond: 'आदेश किस पर लागू है', cStrength: 'मात्रा', cForm: 'रूप', cUse: 'किसके लिए', cAge: 'उम्र', cSet: 'घटक', cCond: 'शर्त', uHuman: 'इंसान', uAnimal: 'पशु', uBoth: 'इंसान और पशु', uFood: 'दूध, अंडे या मांस देने वाले पशु', ageUnder: '{n} साल से कम', above: '{n} से ज़्यादा', below: '{n} से कम',
  setExact: 'ठीक यही मेल, न कम न ज़्यादा', setContains: 'हर दवा जिसमें यह हो', setWithOther: 'केवल जब दूसरी दवा के साथ मिली हो', asPrinted: 'आदेश में जैसा छपा है (अंग्रेज़ी)',
  changed: 'क्या-क्या बदला', rbText: 'PDF के अंदर के पाठ से कोड ने पढ़ा।', rbPatram: 'पन्ने के चित्र से Patram 1.5 ने पढ़ा।', rbAi: 'पन्ने के चित्र से एक AI रीडर ने पढ़ा।', qOnce: '{date} का {no} एक बार पढ़ा गया है। दूसरी बार पढ़ना बाक़ी है।', rbPending: 'स्कैन से एक बार पढ़ा गया।', rbList: 'नियामक की अपनी सूची से लिया।', rbCourt: 'अदालत ने क्या किया, जैसा इस स्रोत में लिखा है।', inReview: 'दूसरी जाँच बाक़ी',
  proof: 'राजपत्र का पन्ना', zoom: 'पन्ने का चित्र बड़ा करें', proofAlt: '{date} के {no} का चित्र', noProof: 'इस पन्ने का चित्र अभी हमारे पास नहीं है। मूल आदेश खोलें।', page: 'पन्ना {n}', openPdf: 'आधिकारिक फ़ाइल खोलें', openQ: 'अभी तय नहीं',
  otherOrders: 'इस दवा पर दूसरे आदेश ({n})', dataUpTo: 'हमारा डेटा {date} तक का है। इसके बाद नया आदेश आया हो सकता है।',
  chSub: '{date} तक के आदेश और अदालती फ़ैसले, नए पहले।', chFilter: 'किसके आदेश दिखाएँ', fAll: 'सभी', fHuman: 'इंसान', fAnimal: 'पशु', nItems: '{n} दवाएँ दिखाएँ', older: 'पुराने दिखाएँ', chNone: 'यहाँ अभी कोई आदेश नहीं है।',
  fresh: 'डेटा {date} तक, {n} प्रविष्टियाँ।', offReady: 'इस फ़ोन में सहेजा गया, बिना नेटवर्क के चलता है।', loading: 'आदेश लोड हो रहे हैं।', noData: 'आदेश लोड नहीं हो सके। एक बार नेटवर्क से जुड़कर यह पेज फिर खोलें।', newData: 'नया डेटा तैयार है।', reload: 'लोड करें',
  footPrivate: 'आप जो लिखते हैं, वह इसी फ़ोन में रहता है। न खाता, न निगरानी।', footWho: 'यह एक स्वतंत्र प्रोजेक्ट है, सरकारी वेबसाइट नहीं।', howOnly: '',
  howLede: 'हर जानकारी छपे हुए आदेश, नियामक की सूची या अदालत के फ़ैसले के किसी ब्योरे से आती है। मिलान, फ़ैसला और तारीख़ों का हिसाब कोड करता है। यहाँ किसी दवा पर मॉडल की राय नहीं है।',
  h1Title: 'पन्ने से जवाब तक', h1a: 'नए राजपत्रों की PDF में साफ़ पाठ होता है, उसे कोड पढ़ता है। पुराने राजपत्र सिर्फ़ काग़ज़ की तस्वीर हैं। Patram 1.5 वह तस्वीर पढ़कर आठ बातें भरता है: संख्या, तारीख़ें, धारा, कार्रवाई, दवाएँ, दायरा और वे पुराने आदेश जिन्हें यह बदलता है।', h1b: 'वही तस्वीर दूसरी बार अलग ढंग से पढ़ी जाती है: आदेश शब्द-दर-शब्द उतारा जाता है और कोड उसमें से वही आठ बातें निकालता है।', h1c: 'कोड दोनों पाठों की हर बात का मिलान करता है।',
  hsTitle: 'इस फ़ोन की जानकारी कहाँ से आई', hsText: 'PDF के पाठ से कोड के पढ़े आदेश', hsList: 'नियामक की सूचियों से लिए आदेश', hsAi: 'पन्ने के चित्र से AI रीडर के पढ़े आदेश', hsCourt: 'अदालतों ने क्या किया, जैसा स्रोत में लिखा है', hsPatram: 'Patram 1.5 के पढ़े स्कैन आदेश', hsPending: 'एक बार पढ़े गए स्कैन आदेश, दूसरी बार पढ़ना बाक़ी', h1d: 'हर आदेश तारीख़ों की एक कड़ी में जुड़ता है, बाद की वापसी और अदालती फ़ैसलों के साथ। आपको दिखने वाली स्थिति उसी कड़ी से निकलती है।',
  h2Title: 'हर जानकारी का क्या होता है', oAccept: 'स्वीकार', oAcceptT: 'स्कैन में दोनों पाठ एक जैसे हैं और जानकारी सही रूप में है। PDF का साफ़ पाठ कोड एक ही बार पढ़ता है।', oReview: 'दोबारा जाँच', oReviewT: 'पाठ अलग हैं, मॉडल को भरोसा कम था, या अभी एक ही बार पढ़ा गया है। किसी व्यक्ति की जाँच बाक़ी रहती है और पेज पर निशान दिखता है।', oAbstain: 'खाली छोड़ना', oAbstainT: 'पन्ने पर यह लिखा नहीं है, या पढ़ा नहीं जा सका। हम जगह खाली छोड़ते हैं, अंदाज़ा नहीं लगाते।',
  h3Title: 'चित्र क्यों पढ़ना पड़ता है', h3a: 'कई पुराने राजपत्र स्कैन हैं। कुछ में छिपा हुआ पाठ है जो कभी कंप्यूटर ने अंदाज़े से बनाया था, और वह ग़लत हो सकता है। यह 2009 का एक दवा पर आदेश है।', h3Page: 'पन्ने पर क्या छपा है', h3Text: 'PDF का छिपा पाठ क्या कहता है', h3Alt: 'राजपत्र की छपी पंक्ति: 60. Rimonabant.', h3b: 'पन्ने पर Rimonabant छपा है। जिस पंक्ति में रोक है, वहाँ छिपे पाठ में Rirnonabant है। हाल के राजपत्रों का पाठ साफ़ है और उन्हें साधारण कोड भी उतना ही ठीक पढ़ता है।',
  h4Title: 'यह क्या नहीं कर सकता', l1: 'इसे हर आदेश का पता नहीं। जो दवा यहाँ न मिले, उसे हम हरी झंडी नहीं देते।', l2: 'यह ब्रांड के नाम नहीं जानता। ब्रांड के नीचे छपे घटक लिखें।', l3: 'यह गुणवत्ता, एक्सपायरी या नक़ली पैक नहीं जाँचता, न यह कि किसी मेल को कभी लाइसेंस मिला था या नहीं।', l4: 'यह फ़ोन पर नई फ़ोटो नहीं पढ़ सकता। पढ़ने का काम पहले से कंप्यूटर पर होता है।', l5: 'पूरे डेटा की जाँच किसी फ़ार्मासिस्ट या वकील ने नहीं की है।', l6: 'यह इलाज की सलाह कभी नहीं देता। उसके लिए डॉक्टर, फ़ार्मासिस्ट या पशु चिकित्सक से पूछें।',
  h5Title: 'इस फ़ोन में रखा डेटा', dUpTo: 'आदेश कब तक के', dBuilt: 'कब बना', dOrders: 'प्रविष्टियाँ', dReview: 'जिनमें एक जाँच बाक़ी', dSources: 'पढ़े गए आदेश', dVersion: 'संस्करण', dProofs: 'सहेजे गए राजपत्र पन्ने', saveProofs: 'सभी राजपत्र पन्ने सहेजें ({mb} MB)', nOfM: '{m} में से {n}',
  draftGap: 'नई पंक्तियाँ अभी अंग्रेज़ी में हैं।',
  vLang: 'आप किस भाषा में बोलेंगे', vNone: 'इनमें से कोई नहीं', vEach: 'सुने गए हर शब्द के लिए चुनें: एक नाम, या "इनमें से कोई नहीं"।', vOther: 'या यह था: {word}', vMore: 'मिलती-जुलती आवाज़ वाले और नाम ({n})',
  vLeft: 'दवा के नाम के रूप में समझ नहीं आया: {words}। अगर यह पैक पर छपा है, तो टाइप करें।', vNoLang: 'यह फ़ोन {lang} में नहीं सुन सकता, या बिना नेटवर्क के नहीं सुन सकता। दूसरी भाषा चुनें या नाम टाइप करें।',
  vNoService: 'इस फ़ोन में बोली समझने की सेवा नहीं है। कृपया नाम टाइप करें।', vNoDevice: 'कोई माइक नहीं मिला। कृपया नाम टाइप करें।', vStopped: 'सुनना रुक गया।', vError: 'सुनना नहीं हो पाया। फिर कोशिश करें या नाम टाइप करें।',
  vOnPhone: 'आवाज़ इसी फ़ोन में रहती है।', vPhoneNet: 'आपके फ़ोन की बोली सेवा आवाज़ नेटवर्क पर भेज सकती है। वह हम तक कभी नहीं आती।',
  vSrv: 'Shrutam-2 से सुनवाएँ', vSrvNote: 'Shrutam-2 सर्वर {host} पर चलता है। आपकी आवाज़ वहाँ भेजी जाती है और शब्दों में लिखी जाती है।', vRec: 'रिकॉर्ड हो रहा है। नाम बोलें, फिर बटन दबाएँ।', vSend: 'रोकें और भेजें', vSending: 'Shrutam-2 शब्द लिख रहा है।', vBy: '{host} पर Shrutam-2 ने लिखा', vSrvFail: 'सर्वर इसे लिख नहीं पाया। फिर कोशिश करें या नाम टाइप करें।',
  noVoiceT: 'इस फ़ोन में {lang} की आवाज़ नहीं है, इसलिए जवाब बोलकर नहीं सुनाया गया। पूरा जवाब यहाँ लिखा है।', clipsOnly: 'रिकॉर्ड की हुई आवाज़ सिर्फ़ नतीजा बताती है। नाम, संख्या और तारीख़ें यहाँ लिखी हैं।', readBroke: 'सुनाना बीच में रुक गया। पूरा जवाब यहाँ लिखा है।',
  voiceAway: 'यह ब्राउज़र इंटरनेट की एक सेवा से बोलकर सुनाता है। जवाब का पाठ वहाँ भेजा जाएगा।', voiceAnyway: 'फिर भी सुनाएँ',
  oddText: '“{text}” में किसी घटक का नाम नहीं मिला। नाम लिखें, जैसे nimesulide 200 mg, या यह खाना ख़ाली कर दें।', tooLong: 'यह सूची एक जाँच के लिए बहुत लंबी है, इसलिए कुछ भी नहीं जाँचा गया।', broke: 'जाँच पूरी नहीं हुई, इसलिए कोई जवाब नहीं है। यह पेज फिर से खोलें।',
  packCode: 'पैक का कोड', pcTitle: 'पैक पर छपे कोड से नाम लें', pcScan: 'कैमरे से स्कैन करें', pcStop: 'कैमरा बंद करें', pcHold: 'कोड को चित्र के बीच में रखें।', pcPaste: 'कोड का पाठ', pcRead: 'यह पाठ पढ़ें', pcEmpty: 'पहले कोड का पाठ यहाँ डालें।',
  pcCompare: 'पैक से मिलाएँ। क्या हर घटक यहाँ है? जहाँ पैक पर कुछ और लिखा हो, वहाँ से निशान हटाएँ।', pcNoStrength: 'कोड में मात्रा नहीं है', pcUse: 'पैक पर भी यही लिखा है, जाँचें', pcKeep: 'कम से कम एक नाम रखें, या नाम ख़ुद लिखें।', pcAlso: 'कोड में यह भी है', pcBrand: 'ब्रांड', pcBatch: 'बैच', pcMade: 'कब बनी', pcExpires: 'एक्सपायरी', pcMaker: 'निर्माता', pcRaw: 'कोड में लिखा है',
  pcLink: 'इस कोड में सिर्फ़ एक वेब पता है: {host}। हमने उसे नहीं खोला। पैक पर छपे नाम लिखें।', pcHost: 'कोड में एक वेब पता भी है: {host}। हमने उसे नहीं खोला।', pcUnknown: 'इस कोड में दवा का कोई नाम नहीं मिला। पैक पर छपे नाम लिखें।',
  pcUnavailable: 'यहाँ कैमरे से कोड स्कैन नहीं हो सकता। अगर आपके पास कोड का पाठ है, तो उसे यहाँ डालें।', pcBlocked: 'इस पेज के लिए कैमरा बंद है। कोड का पाठ डालें या नाम लिखें।', pcNoCamera: 'कैमरा नहीं खुला। कोड का पाठ डालें या नाम लिखें।', pcNothing: 'कोई कोड नहीं पढ़ा गया। ज़्यादा रोशनी में फिर कोशिश करें या नाम लिखें।',
  watch: 'निगरानी सूची', watchN: 'निगरानी सूची ({n})', wNews: 'आपकी निगरानी सूची में पिछली बार देखने के बाद के बदलाव: {n}', wShow: 'देखें', wSub: 'हम इन नामों को इस फ़ोन में रखे {date} तक के आदेशों से मिलाते हैं। यह सूची इसी फ़ोन में रहती है।', wName: 'किस घटक पर नज़र रखनी है', wEmpty: 'एक घटक जोड़ें। कोई नया आदेश या फ़ैसला उसे बदलेगा, तो पहला पन्ना बताएगा।',
  wChanged: 'पिछली बार देखने के बाद क्या बदला', wUpTo: 'आपने {date} तक के आदेश देख लिए हैं।', wNothing: '{date} के बाद की तारीख़ वाला कोई आदेश या फ़ैसला आपके नामों को नहीं बदलता।', wSeen: 'देख लिया', wRest: '{n} और दिखाएँ', wHits: 'जिन आदेशों में नाम है: {n}', wLast: 'आख़िरी बदलाव {date}', wDrop: '{name} को सूची से हटाएँ', wHave: '{name} पहले से सूची में है।', wNoStore: 'यह ब्राउज़र पेज को सूची रखने नहीं देता।', wAdd: 'निगरानी सूची में जोड़ें', wOn: 'आपकी निगरानी सूची में है',
  rdOpen: 'राजपत्र का पन्ना पढ़ें', rdTitle: 'राजपत्र का पन्ना पढ़ें', rdCache: 'यह सर्वर Patram 1.5 के पहले से सहेजे गए पाठ दिखाता है। पन्ना तभी पहचाना जाता है जब आप ठीक वही चित्र फ़ाइल दें जो पढ़ी गई थी। नई फ़ोटो का जवाब नहीं मिलेगा।', rdPatram: 'इस सर्वर पर Patram 1.5 पन्ने को दो बार, दो तरीक़ों से पढ़ता है और कोड दोनों को मिलाता है। इसमें कुछ मिनट लग सकते हैं।',
  rdSent: 'चित्र {host} को भेजा जाता है। यहाँ पढ़ी गई बात से आपके फ़ोन के आदेश नहीं बदलते।', rdPick: 'पन्नों के चित्र चुनें', rdPhoto: 'फ़ोटो लें', rdLimits: 'PNG या JPEG, एक आदेश के ज़्यादा से ज़्यादा 6 पन्ने, कुल 12 MB।', rdKnown: 'इस सर्वर के पढ़े हुए पन्ने', rdTooMany: 'यह 6 पन्नों या 12 MB से ज़्यादा है।', rdType: 'सिर्फ़ PNG और JPEG चित्र पढ़े जा सकते हैं।',
  rdQueued: 'पढ़ना बाक़ी है: अभी दूसरा पन्ना पढ़ा जा रहा है।', rdRunning: 'पन्ना पढ़ा जा रहा है।', rdUnknown: 'इस पन्ने का जवाब नहीं है', rdUnknownT: 'ठीक इसी पन्ने का कोई सहेजा हुआ पाठ हमारे पास नहीं है, इसलिए हम इसके बारे में कुछ नहीं कहते। नए पन्ने के लिए ग्राफ़िक्स कार्ड पर Patram 1.5 चाहिए।', rdError: 'पन्ना पढ़ा नहीं जा सका', rdErrorT: 'हम इसके बारे में कुछ नहीं कहते।', rdGone: 'सर्वर से जवाब नहीं आया। फिर कोशिश करें।', rdNone: 'यहाँ पन्ना पढ़ने की सुविधा नहीं है। यह तभी चलती है जब यह ऐप किसी RokPatra सर्वर से खोला जाए।',
  rdSaved: 'Patram 1.5 का पहले से सहेजा हुआ पाठ।', rdNow: 'इस सर्वर पर Patram 1.5 ने {n} सेकंड में पढ़ा।', rdFixture: 'यह परीक्षण के लिए बनाया गया डेटा है, इस पन्ने का पाठ नहीं।', rdPage: 'पन्ना {n}, कुल {m}', rdLarger: 'बड़ा करें', rdSmaller: 'छोटा करें',
  rdAccept: 'स्वीकार', rdReview: 'किसी व्यक्ति को भेजा', rdAbstain: 'जवाब नहीं दिया', rdNoneHere: 'कोई जानकारी नहीं।', rdA: 'पहला पाठ', rdB: 'दूसरा पाठ', rdNotStated: 'पन्ने पर यह नहीं दिया है।', rdNothing: 'कुछ नहीं पढ़ा गया', rdLeft: 'इसे हम खुला छोड़ते हैं। पन्ना देखें।', rdMissing: 'सर्वर ने इसके लिए कुछ नहीं दिया।',
  f_notification_no: 'संख्या', f_order_date: 'आदेश की तारीख़', f_publication_date: 'छपने की तारीख़', f_legal_section: 'क़ानून की धारा', f_action: 'आदेश क्या करता है', f_drugs: 'दवाएँ', f_scope: 'किस तक सीमित', f_acts_on: 'किन पुराने आदेशों को बदलता है',
  a_prohibit: 'रोक लगाता है', a_suspend: 'निलंबित करता है', a_restrict: 'शर्त लगाता है', a_revoke: 'पुराना आदेश वापस लेता है', a_amend: 'पुराना आदेश बदलता है', a_correct: 'छपाई की ग़लती सुधारता है', a_draft: 'सिर्फ़ मसौदा', a_none: 'दवा रोकने के बारे में नहीं',
  y_limit_words: 'आदेश में सीमा बताने वाले शब्द हैं, जो यहाँ नहीं दिखते।', y_only_one_act: 'आदेश बनाने, बेचने और बाँटने में से कुछ को ही रोकता है।', y_strength_not_placed: 'एक मात्रा छपी है जो किसी घटक के साथ नहीं रखी गई।', y_list_has_a_gap: 'सूची में कोई नाम छूटा लगता है।', y_not_copied: 'पहले पाठ में ऐसे शब्द हैं जो दूसरे पाठ ने नहीं उतारे।', y_other_words: 'आदेश में ऐसे शब्द भी हैं जो कुछ और बताते हैं।', y_should_be_there: 'ऐसे आदेश में यह होता है, पर कुछ पढ़ा नहीं गया।', y_start_not_copied: 'आदेश की शुरुआत नहीं उतारी गई, इसलिए कोई पुराना आदेश छूटा हो सकता है।', y_weekday_differs: 'पन्ने पर छपा दिन तारीख़ से मेल नहीं खाता।', y_days_apart: 'आदेश और उसके छपने में 60 दिन से ज़्यादा का अंतर है।',
  y_own_number_given: 'पहले पाठ ने पुराने आदेश की जगह इसी की या अगले आदेश की संख्या दी।', y_not_in_the_order: 'पन्ने पर पुराने आदेश का नाम है, पर आदेश देने वाले शब्दों में नहीं।', y_ocr_lacks_number: 'पन्ने पर अगले आदेश की संख्या भी हो सकती है, और साधारण OCR इसकी पुष्टि नहीं करता।',
  y_words_left: 'आदेश में ऐसे शब्द हैं जो न दवाओं में हैं, न सीमा में।', y_scope_of_some: 'सीमा सूची की कुछ ही प्रविष्टियों के साथ छपी है।', y_one_or_two: 'ये अलग-अलग दवाएँ हो सकती हैं, एक मिश्रण नहीं।', y_order_not_seen: 'उतारे गए शब्दों में कोई आदेश नहीं है। वह दूसरे पन्ने पर हो सकता है।', y_line_left_out: 'आदेश की एक पंक्ति में हिंदी भी है और उसका उपयोग नहीं हुआ।', y_number_left_out: 'उतारे गए शब्दों में एक और आदेश है जो जवाब में नहीं है।', y_ocr_shows_more: 'साधारण OCR को पन्ने पर कुछ और या कुछ अलग दिखा।',
  y_not_stated: 'दोनों पाठ कहते हैं कि पन्ने पर यह नहीं दिया है।', y_readings_agree: 'दोनों पाठ एक ही बात कहते हैं।', y_hindi_agrees: 'पन्ने का हिंदी हिस्सा भी यही कहता है।', y_hindi_is_next: 'यहाँ की हिंदी अगले आदेश की है।', y_no_second_witness: 'मिलाने के लिए पन्ने पर हिंदी में कोई संख्या या तारीख़ नहीं है।', y_no_token_probability: 'मॉडल को कितना भरोसा था, यह पता नहीं, इसलिए वह जाँच नहीं हुई।', y_series_filled: 'छूटी हुई श्रेणी (G.S.R. या S.O.) दूसरे पाठ से ली गई।', y_damaged: 'पन्ना या एक पाठ यहाँ पढ़ने लायक़ नहीं है।', y_not_an_order: 'आदेश की संख्या नहीं पढ़ी गई, इसलिए यह शायद राजपत्र का आदेश नहीं है।', y_page_not_readable: 'दोनों पाठ ख़ाली हैं और पन्ना पढ़ने लायक़ है, इसका कोई सबूत नहीं।', y_no_operative_text: 'आदेश देने वाला हिस्सा इन पन्नों पर नहीं है।', y_ban_without_drug: 'आदेश कुछ रोकता है, पर दवा का नाम नहीं पढ़ा गया।', y_no_reading: 'दो में से एक पाठ नहीं है।', y_cut_off: 'जवाब यहाँ कट गया।', y_not_answered: 'पहले पाठ में यह छूट गया।', y_bad_form: 'जानकारी सही रूप में नहीं है।', y_dates_out_of_order: 'तारीख़ें ऐसे क्रम में हैं जो हो नहीं सकता।', y_readings_differ: 'दोनों पाठ एक जैसे नहीं हैं।', y_earlier_order_left_out: 'एक पाठ में एक पुराना आदेश है जो दूसरे में नहीं है।', y_hindi_differs: 'पन्ने का हिंदी हिस्सा कुछ और कहता है।', y_low_probability: 'मॉडल को पूरा भरोसा नहीं था।',
  readNoteSrv: 'ये पैक चित्र हैं, असली ब्रांड नहीं। इनका पाठ पहले से लिखा हुआ है। यहाँ पैक की फ़ोटो नहीं पढ़ी जा सकती।', l4Srv: 'फ़ोन ख़ुद फ़ोटो नहीं पढ़ सकता। यह सर्वर राजपत्र का पन्ना पढ़ सकता है, पैक नहीं।',
  more: 'और पन्ने', rStock: 'स्टॉक जाँच', rOrders: 'आदेश', rAsk: 'पूछें', rRegistry: 'रजिस्टर', rPoster: 'पोस्टर',
},
};

/** Hindi for the short conditions and forms in the registry, found by their exact English text. The English is always shown with a condition.
 *  Long legal conditions are left in English on purpose: they have to be read as printed. */
export const PRINTED = { en: { 'with enteric coated tablet': 'one drug as an enteric coated tablet', 'with enteric coated granules': 'one drug as enteric coated granules', 'plain tablet': 'tablet, not dispersible' }, hi: {
  'The manufacturer must print the warning "fixed dose combination shall not be used in children below four years of age" on the label and package insert or the promotional literature.': 'निर्माता को लेबल और पैकेज इंसर्ट या प्रचार सामग्री पर यह चेतावनी छापनी होगी: "यह मिश्रित दवा चार साल से कम उम्र के बच्चों को नहीं देनी है"।',
  'For use in any food producing animal rearing system. The order stops import, making, sale and distribution.': 'खाने की चीज़ें देने वाले पशुओं के पालन में इस्तेमाल के लिए। आदेश आयात, बनाना, बेचना और बाँटना, सब रोकता है।',
  'For food producing animals, poultry, aqua farming and animal feed supplements.': 'दूध, अंडे या मांस देने वाले पशुओं, मुर्गी पालन, मछली पालन और पशु आहार के लिए।',
  'Retail sale only on the conditions for Schedule H1 drugs: a prescription, and a record kept by the shop.': 'दुकान से बिक्री सिर्फ़ शेड्यूल H1 की शर्तों पर: डॉक्टर की पर्ची ज़रूरी है और दुकान को रिकॉर्ड रखना है।',
  'Import only, under section 10A.': 'यह आदेश सिर्फ़ आयात पर है (धारा 10A)।',
  'The label must say "Not to be used as appetite stimulant".': 'लेबल पर लिखा होना चाहिए: "भूख बढ़ाने के लिए इस्तेमाल न करें"।',
  'the manufacture, sale or distribution of the said drug shall be for suspension only': 'यह दवा सिर्फ़ सस्पेंशन के रूप में बनाई, बेची या बाँटी जा सकती है।',
  'The order says that only public sector companies may make it for sale in India, and that the label must carry a barcode. Import is prohibited separately by G.S.R. 390(E).': 'आदेश कहता है कि भारत में बेचने के लिए इसे सिर्फ़ सरकारी कंपनियाँ बनाएँगी और लेबल पर बारकोड होगा। इसके आयात पर G.S.R. 390(E) से अलग रोक है।',
  'The order names serodiagnostic kits only. Import is prohibited separately by G.S.R. 433(E).': 'आदेश में सिर्फ़ सीरोडायग्नोस्टिक किट का नाम है। इनके आयात पर G.S.R. 433(E) से अलग रोक है।',
  'The order names tests that look for antibodies. Tests that look for antigens are another kind and are not named. Import is prohibited separately by G.S.R. 1074(E).': 'आदेश में एंटीबॉडी ढूँढने वाले टेस्ट का नाम है। एंटीजन ढूँढने वाले टेस्ट दूसरी तरह के हैं और उनका नाम इसमें नहीं है। आयात पर G.S.R. 1074(E) से अलग रोक है।',
  'An injection for people may be sold only in packs that hold a single dose. For animals the drug is prohibited by G.S.R. 499(E).': 'इंसानों का इंजेक्शन सिर्फ़ ऐसे पैक में बिक सकता है, जिसमें एक ही ख़ुराक हो। पशुओं के लिए इस दवा पर G.S.R. 499(E) से प्रतिबंध है।',
  'The pack insert must say that the drug is not the first line of therapy for diabetes, and carry the box warning on bladder cancer and heart failure.': 'पैक के अंदर के पर्चे में लिखा होना चाहिए कि यह डायबिटीज़ की पहली दवा नहीं है, और मूत्राशय के कैंसर व हार्ट फ़ेल होने की चेतावनी होनी चाहिए।',
  'For cancer pain only, not more than 300 mg a day (G.S.R. 367(E) of 13 April 2017).': 'सिर्फ़ कैंसर के दर्द के लिए, दिन में 300 mg से ज़्यादा नहीं (13 अप्रैल 2017 का G.S.R. 367(E))।',
  'The 2011 order was about one use only: induction of ovulation in anovulatory infertility.': '2011 का आदेश सिर्फ़ एक इस्तेमाल पर था: बाँझपन में अंडा बनाने के लिए दवा देना।',
  'Only with the conditions in G.S.R. 86(E) of 13 February 2014.': 'सिर्फ़ 13 फ़रवरी 2014 के G.S.R. 86(E) की शर्तों के साथ।',
  'Except topical application for wound healing and injection for pelvic inflammatory disease (G.S.R. 418(E) of 30 May 2011).': 'दो इस्तेमाल इस रोक से बाहर हैं: घाव भरने के लिए त्वचा पर लगाना, और पेल्विक सूजन की बीमारी में इंजेक्शन (30 मई 2011 का G.S.R. 418(E))।',
  'oral, immediate release': 'मुँह से ली जाने वाली, सामान्य (SR या ER नहीं)', 'sustained release': 'धीरे घुलने वाली (SR)', 'oral, injection': 'मुँह से या इंजेक्शन', 'capsule, tablet': 'कैप्सूल, गोली',
  'syrup, suspension, oral liquid': 'सिरप, सस्पेंशन या पीने की दवा', 'oral liquid': 'पीने की दवा', tablet: 'गोली', capsule: 'कैप्सूल', injection: 'इंजेक्शन', syrup: 'सिरप', suspension: 'सस्पेंशन', kit: 'किट',
  'ear drops': 'कान की बूँदें', 'eye ointment': 'आँख का मलहम', 'ointment, eye ointment': 'मलहम, आँख का मलहम', 'topical spray': 'त्वचा का स्प्रे', soap: 'साबुन',
  'dispersible tablet': 'पानी में घुलने वाली गोली, dispersible', 'with enteric coated tablet': 'एक दवा enteric coated गोली में', 'with enteric coated granules': 'एक दवा enteric coated दानों में', tonic: 'टॉनिक', 'plain tablet': 'गोली, dispersible नहीं',
  'eye drops': 'आँख की बूँदें', 'nasal drops': 'नाक की बूँदें', 'skin ointment': 'त्वचा का मलहम', 'nasal spray': 'नाक का स्प्रे', ointment: 'मलहम',
  drops: 'ड्रॉप', cream: 'क्रीम', lotion: 'लोशन', spray: 'स्प्रे', inhaler: 'इनहेलर', gel: 'जेल', oral: 'मुँह से ली जाने वाली',
} };
/** The machine drafts are half the words in the app, so they are fetched only when someone picks one of those languages. */
export async function loadLang(lang) {
  if (LANGS[lang]?.draft && !S[lang]) Object.assign(S, (await import('./strings-drafts.js')).DRAFTS);
}
const FORM_CHOICES = [['fTablet', { form: 'tablet', release: 'immediate' }], ['fTabletSR', { form: 'tablet', release: 'modified' }], ['fCapsule', { form: 'capsule' }], ['fLiquid', { form: 'syrup' }],
  ['fInjection', { form: 'injection' }], ['fCream', { form: 'cream' }], ['fDrops', { form: 'drops' }], ['fKit', { form: 'kit' }]];
/** t(key, {blanks}). t.own(key) is false when a draft has no line for it and the English one is shown. t.english keeps those lines as they came out:
 *  the page marks them with lang="en". */
export function translator(lang) {
  const own = S[lang] || {}, base = S.en;
  const mine = key => own[key] ?? (key.startsWith('o_') ? own['s_' + key.slice(2)] : undefined);
  const english = new Set(), keep = (out, foreign) => { if (foreign && LANGS[lang]?.draft) english.add(out); return out; };
  const joined = (parts, by) => keep(parts.filter(Boolean).join(by), parts.some(p => english.has(p)));
  const t = (key, vars = {}) => keep((mine(key) ?? base[key] ?? base['s_' + key.slice(2)] ?? key).replace(/\{(\w+)\}/g, (_, k) => vars[k] ?? ''), mine(key) === undefined || Object.values(vars).some(v => english.has(v)));
  t.english = english;
  t.own = key => mine(key) !== undefined;
  t.gaps = Object.keys(base).some(k => mine(k) === undefined);
  const oneLine = no => String(no).replace(/ /g, '\u00a0'), form = t.form = f => PRINTED[lang]?.[f] ?? PRINTED.en[f] ?? f ?? '';
  /** Who and what form an order is about, for behind the name. Without it the line would say too much: nimesulide is stopped for children, not for all. */
  t.scope = e => joined([e.species === 'animal' ? t(e.animals === 'food' ? 'uFood' : 'uAnimal') : '', e.age_below && e.action !== 'restrict' ? t('ageUnder', { n: e.age_below }) : '', form(e.form)], ', ');
  /** An order that lives on only in the story of a later one. m: a match of check() with "via". Says what the order did and what came after it. */
  t.older = (m, day) => {
    const { no, date, what } = m.via, said = did(what, lang) ?? what;
    const first = said.replace(` by ${no}`, '').replace(`${no} से `, '').replace(`${no} was `, '').replace(`${no} `, '');       // the number is already said
    const steps = m.later.map(s => [s.date, did(s.what, lang)]).filter(([, words]) => words).map(([d, words]) => `${day(d)}: ${words}`);
    return joined([t('s_then', { no: oneLine(no), date: day(date), did: first }), steps.length ? t('s_after', { steps: steps.join('; ') }) : ''], ' ');
  };
  /** What the orders name differently from what was typed: [what lies outside the printed conditions, the orders that name something else].
   *  An outright stop needs no such lines, and while a question is open there is nothing to say yet. */
  t.notes = r => {
    const [top] = r.matches, quiet = r.result === 'MATCH' ? ['prohibited', 'suspended'].includes(top.status) : r.result !== 'CONDITIONAL' || r.ask.length;
    if (quiet) return ['', []];
    const live = r.matches.filter(m => m.applies === 'no' && ['prohibited', 'suspended', 'restricted'].includes(m.status));
    const lines = ['strength', 'form', 'age', 'species'].map(k => {
      const list = [...new Set(live.filter(m => m.why_not.includes(k)).map(m => oneLine(m.id.split('|')[0]) + (k === 'form' && m.form ? ` (${form(m.form)})` : '')))];
      return list.length ? t('n_' + k, { list: list.join(', ') }) : '';
    }).filter(Boolean);
    return [joined((top.misses ?? []).map(k => t('m_' + k)), ' '), lines.length ? [...lines, t('notNamed')] : []];
  };
  /** The next question about the form: [question, [[label, what it sets]], true when someone may not be able to tell]. named: the form each open order names.
   *  Once the plain form is known, the question is about the kind that the order prints. */
  t.formAsk = (named, { form: have, release, coat }) => {
    const names = [...new Set(named.filter(Boolean).flatMap(f => f.split(',').map(p => p.trim())))], has = rx => names.find(n => rx.test(n));
    const word = f => form(f).replace(/^./, c => c.toUpperCase()), kinds = (...list) => [t('qForm'), list.map(f => [word(f), { form: f }]), false];
    const yes = (name, set, not) => [t('qThisForm', { form: form(name) }), [[t('formYes', { form: form(name) }), set], ...not ? [[t('formNo'), not]] : []], !not];
    if (!have && !release) {
      const list = FORM_CHOICES.flatMap(([k, set]) => k === 'fCream' && has(/ointment/) ? [['fOintment', { form: 'ointment' }], ['fOnlyCream', { form: 'cream' }]] : [[k, set]]);
      return [t('qForm'), [...list.map(([k, set]) => [t(k), set]), ...has(/spray/) ? [[t('fSpray'), { form: 'spray' }]] : [], ...has(/^soap$/) ? [[word('soap'), { form: 'soap' }]] : []], false];
    }
    if (have === 'tablet' && has(/^dispersible tablet$/)) return [t('qForm'), [[t('fDispersible'), { form: 'dispersible tablet' }], [t('fNotDispersible'), { form: 'plain tablet' }]], false];
    if (have === 'drops' && has(/drops$/)) return kinds('ear drops', 'eye drops', 'nasal drops');
    if (have === 'drops' && has(/^oral liquid$/)) return yes('oral liquid', { form: 'oral liquid' }, { form: 'eye drops' });
    if (have === 'ointment' && has(/ointment$/)) return kinds('eye ointment', 'skin ointment');
    if (have === 'spray' && has(/spray$/)) return kinds('topical spray', 'nasal spray');
    if (!release && has(/^sustained release$/)) return yes('sustained release', { release: 'modified' }, { release: 'immediate' });
    const coated = !coat && has(/^with enteric coated/), other = names.find(n => !/release$|^with enteric coated/.test(n) && n !== have);
    return coated ? yes(coated, { coat: 'enteric' }, { coat: 'none' }) : other ? yes(other, { form: other }) : [t('qForm'), FORM_CHOICES.map(([k, set]) => [t(k), set]), false];
  };
  return t;
}
