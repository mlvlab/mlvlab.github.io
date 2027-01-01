const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const root = path.resolve(__dirname, '..');
const template = fs.readFileSync(path.join(root, 'template.html'), 'utf8');
const script = template.match(/<script>\s*([\s\S]*?)<\/script>/)[1];
// Load the real renderers without starting browser routing.
const definitions = script.slice(0, script.indexOf("\ndocument.getElementById('tabs')"));
const snapshot = JSON.parse(fs.readFileSync(path.join(root, 'snapshot/site_data.json'), 'utf8'));

function setup({site = {}, highlights = []} = {}) {
  const data = structuredClone(snapshot);
  data.highlights = highlights;
  data.news = [
    {date: '2026-10-13', md: 'First'},
    {date: '2026-10-12', md: 'Second'},
    {date: '2026-10-11', md: 'Third'},
  ];
  Object.assign(data.site, {home_news_count: 1}, site);
  const nodes = {
    assets: {textContent: '{}'}, data: {textContent: JSON.stringify(data)},
    morenews: {}, newslist: {innerHTML: ''}, cidx: {}, ccap: {}, cprev: {}, cnext: {},
    'collab-toggle': {setAttribute(name, value) { this[name] = value; }},
  };
  // Only the DOM boundary is replaced; the production renderers and handlers run unchanged.
  const images = highlights.map(() => ({classList: {toggle() {}}}));
  const timers = [];
  const context = vm.createContext({
    document: {getElementById: id => nodes[id], querySelectorAll: () => images},
    window: {}, setInterval: callback => {timers.push(callback); return timers.length;}, clearInterval() {},
  });
  vm.runInContext(definitions, context);
  return {context, nodes, timers};
}

function routeSetup({reduced = false, animation = true, highlights = []} = {}) {
  const state = setup({highlights});
  const {context, nodes} = state;
  const element = () => {
    const classes = new Set();
    return {
      attributes: {}, style: {}, focuses: [],
      classList: {
        add: (...names) => names.forEach(name => classes.add(name)),
        remove: (...names) => names.forEach(name => classes.delete(name)),
        contains: name => classes.has(name),
        toggle(name, force = !classes.has(name)) { force ? classes.add(name) : classes.delete(name); },
      },
      setAttribute(name, value) { this.attributes[name] = value; },
      removeAttribute(name) { delete this.attributes[name]; },
      focus(options) { this.focuses.push(options); },
      getBoundingClientRect: () => ({top: 0, bottom: 100}),
    };
  };
  const header = element();
  const links = Array.from(vm.runInContext('TABS', context), ([page]) => ({...element(), dataset: {p: page}}));
  const animations = [], observers = [], clearedIntervals = [], scrolls = [];
  const pending = new Map(), scheduled = [];
  const main = element();
  let content = '', revealNodes = [];
  Object.defineProperty(main, 'innerHTML', {
    get: () => content,
    set(value) { content = value; revealNodes = [element()]; },
  });
  if (animation) main.animate = (frames, options) => {
    const entry = {frames, options, cancelled: false, cancel() { this.cancelled = true; }};
    animations.push(entry);
    return entry;
  };
  Object.assign(nodes, {main, tabs: element(), menubtn: element(), plist: element(), pnote: element(), pq: element()});
  const originalQuery = context.document.querySelectorAll;
  const revealSelector = vm.runInContext('REVEAL_SEL', context);
  context.document.querySelector = selector => selector === '.top' ? header
    : selector === '.toolbar' ? nodes.toolbar || null : null;
  context.document.querySelectorAll = selector => selector === 'nav.tabs a' ? links
    : selector === '#carousel .frame img' ? originalQuery(selector)
    : selector === revealSelector ? revealNodes : [];
  context.window.matchMedia = () => ({matches: reduced});
  context.window.scrollY = 0;
  context.window.scrollTo = options => scrolls.push(options);
  context.location = {hash: '#/home'};
  context.URLSearchParams = URLSearchParams;
  context.innerHeight = 800;
  context.requestAnimationFrame = callback => callback();
  context.clearInterval = id => clearedIntervals.push(id);
  context.setTimeout = callback => { const id = scheduled.push(callback); pending.set(id, callback); return id; };
  context.clearTimeout = id => pending.delete(id);
  context.IntersectionObserver = context.window.IntersectionObserver = class {
    constructor() { this.disconnected = false; this.unobserved = []; observers.push(this); }
    observe() {}
    unobserve(node) { this.unobserved.push(node); }
    disconnect() { this.disconnected = true; }
  };
  return {...state, header, links, animations, observers, clearedIntervals, scrolls, pending, scheduled,
    navigate(hash) { context.location.hash = hash; vm.runInContext('route()', context); },
    target(id) { const calls = []; nodes[id] = {...element(), scrollIntoView: options => calls.push(options)}; return calls; },
  };
}

test('alumni tables show recent graduation months first and keep People Order for ties', () => {
  const {context} = setup();
  const html = vm.runInContext(`(() => {
    const faculty = D.people.find(p => p.group === 'Faculty');
    const sample = D.people.find(p => p.group === 'Doctoral Alumni');
    D.people = [faculty, ...['Doctoral Alumni', "Master's Alumni"].flatMap(group =>
      ['', 'Aug in 2025', 'Feb in 2026', '2026-02', 'Sep in 2026'].map((graduated, i) =>
        ({...sample, group, graduated, name: group.slice(0, 1) + 'Example' + i})))];
    return peoplePage();
  })()`, context);
  for (const prefix of ['D', 'M']) {
    const names = html.match(new RegExp(prefix + 'Example[0-4]', 'g'));
    assert.deepEqual(names, [4, 2, 3, 1, 0].map(i => prefix + 'Example' + i));
  }
});

test('Topic links, filters and paper labels use the ordered Notion names', () => {
  const app = routeSetup();
  vm.runInContext(`
    D.topics = D.topics.slice(0, 2);
    D.topics[0].name = 'Video & Vision';
    D.topics[1].name = 'AI <Agents>';
    D.pubs = [{...D.pubs[0], title:'Video paper', topics:[1]},
              {...D.pubs[1], title:'Agent paper', topics:[2]}];
  `, app.context);
  for (const route of ['#/home', '#/research']) {
    app.navigate(route);
    const links = [...app.nodes.main.innerHTML.matchAll(/href="#\/research\?t=topic(\d+)"[^>]*><span[^>]*>([^<]+)<\/span>/g)];
    assert.deepEqual(links.map(m => m.slice(1)), [['1', 'Video &amp; Vision'], ['2', 'AI &lt;Agents&gt;']]);
  }
  assert.match(app.nodes.main.innerHTML, /2 research topics/);
  app.navigate('#/publications?topic=1');
  assert.match(app.nodes.main.innerHTML, /data-v="1">Video &amp; Vision<\/button>.*data-v="2">AI &lt;Agents&gt;<\/button>/);
  assert.match(app.nodes.pnote.innerHTML, /Video &amp; Vision/);
  assert.match(app.nodes.plist.innerHTML, /Video paper[\s\S]*pub-topics[^>]*><span[^>]*>Video &amp; Vision<\/span>/);
  assert.doesNotMatch(app.nodes.plist.innerHTML, /Agent paper/);
});

test('Research preserves Notion link labels, URLs, bold text and line breaks', () => {
  const {context} = setup();
  context.segments = [
    {text: 'See <details> &\n'},
    {text: '[Project]', bold: true, href: 'https://example.org/AI_(vision)?a=1&b=2'},
    {text: ' or '}, {text: 'code', href: 'https://example.org/code'},
    {text: ' <script>', href: 'javascript:bad()'},
  ];
  const html = vm.runInContext('D.topics[0].desc_segments = segments; researchPage()', context);
  assert.equal(html.match(/<p class="desc">(.*?)<\/p>/)[1],
    'See &lt;details&gt; &amp;<br>' +
    '<a href="https://example.org/AI_(vision)?a=1&amp;b=2" target="_blank" rel="noopener"><strong>[Project]</strong></a>' +
    ' or <a href="https://example.org/code" target="_blank" rel="noopener">code</a> &lt;script&gt;');
});

test('Research renders existing text and Markdown descriptions without unsafe links', () => {
  const {context} = setup();
  context.desc = 'Vision & <AI>\r\n[**Demo**](https://example.org/demo) [text](data:text/html,bad)';
  const html = vm.runInContext('D.topics[0].desc = desc; researchPage()', context);
  assert.equal(html.match(/<p class="desc">(.*?)<\/p>/)[1],
    'Vision &amp; &lt;AI&gt;<br><a href="https://example.org/demo" target="_blank" rel="noopener"><strong>Demo</strong></a> text');
});

test('Research lists use publication topics and order instead of stale curated selections', () => {
  const {context} = setup();
  vm.runInContext(`
    D.topics = D.topics.slice(0, 2).map(t=>({...t, figures:[], related:[{title:'Stale curated paper'}]}));
    const base = D.pubs[0];
    D.pubs = [
      {...base, id:901, title:'Order-first paper', year:2025, topics:[1], presentation:''},
      {...base, id:902, title:'Newer & <safe> paper', year:2026, topics:[1],
       venue_short:'ICML', url:'https://example.org/?a=1&b=2', presentation:'Oral'},
      {...base, id:903, title:'Other topic paper', topics:[2]},
    ];
  `, context);
  const html = vm.runInContext('researchPage()', context);
  const first = html.match(/<section class="topic" id="topic1">([\s\S]*?)<\/section>/)[1];
  assert.match(first, /Topic 01 · 2 papers/);
  assert.match(first, /Related papers/);
  assert.match(first, /Newer &amp; &lt;safe&gt; paper/);
  assert.match(first, /https:\/\/example.org\/\?a=1&amp;b=2/);
  assert.match(first, /ICML '26/);
  assert.match(first, /<span class="muted">Oral<\/span>/);
  assert.ok(first.indexOf('Order-first paper') < first.indexOf('Newer &amp;'));
  assert.doesNotMatch(first, /Other topic paper|Stale curated paper/);
  assert.match(first, /href="#\/publications\?topic=1"/);
});

test('Research counts and lists refresh when a paper is added or moved between topics', () => {
  const {context} = setup();
  vm.runInContext(`
    D.topics = D.topics.slice(0, 2).map(t=>({...t, figures:[], related:[]}));
    const base = D.pubs[0];
    D.pubs = [{...base, title:'Existing paper', topics:[1]}];
    D.pubs.unshift({...base, id:902, title:'New linked paper', url:'https://example.org/new', topics:[1, 2]});
  `, context);
  const before = vm.runInContext('researchPage()', context);
  assert.match(before, /Topic 01 · 2 papers/);
  assert.match(before, /Topic 02 · 1 papers/);
  assert.equal((before.match(/>New linked paper<\/a>/g) || []).length, 2);
  vm.runInContext('D.pubs[0].topics = [2]', context);
  const after = vm.runInContext('researchPage()', context);
  const first = after.match(/<section class="topic" id="topic1">([\s\S]*?)<\/section>/)[1];
  assert.match(first, /Topic 01 · 1 papers/);
  assert.doesNotMatch(first, /New linked paper/);
  assert.equal((after.match(/>New linked paper<\/a>/g) || []).length, 1);
});

test('Research shows ten papers and links the remaining count to the full topic list', () => {
  for (const count of [0, 10, 11, 15]) {
    const app = routeSetup();
    app.context.paperCount = count;
    vm.runInContext(`
      D.topics = [{...D.topics[0], figures:[]}];
      const base = D.pubs[0];
      D.pubs = Array.from({length:paperCount}, (_,i)=>({...base, id:900+i,
        title:'Linked paper '+i, topics:[1]}));
      D.pubs.push({...base, id:999, title:'Other topic paper', topics:[2]});
    `, app.context);
    app.navigate('#/research');
    const research = app.nodes.main.innerHTML;
    assert.equal((research.match(/<li>/g)||[]).length, Math.min(count,10));
    assert.ok(research.includes('Topic 01 · '+count+' papers'));
    if (count > 10) {
      assert.match(research, new RegExp('<a class="more" href="#/publications\\?topic=1"[^>]*>\\+'+(count-10)+' more</a>'));
      assert.doesNotMatch(research, /Linked paper 10/);
    } else assert.doesNotMatch(research, /class="more"/);
    app.navigate('#/publications?topic=1');
    assert.equal((app.nodes.plist.innerHTML.match(/<article class="pub"/g)||[]).length, count);
    assert.doesNotMatch(app.nodes.plist.innerHTML, /Other topic paper/);
  }
});

test('Publication thumbnails initially reference only a poster or a small still', () => {
  const {context} = setup();
  vm.runInContext(`Object.assign(A, {full:'img/full.mp4', small:'img/small.mp4',
    still:'img/still.webp', preview:'img/small.webp', figure:'img/full.webp'})`,context);
  const thumb = fields=>{
    context.paper={id:4, ...fields};
    return vm.runInContext('publicationThumbnail(paper)',context);
  };
  for(const paper of [{thumb:'full', preview:'small', poster:'still'},
    {thumb:'figure', preview:'preview', poster:'still'}, {thumb:'figure', poster:'still'}]){
    const html=thumb(paper);
    assert.match(html, /src="img\/still.webp" alt="" loading="lazy"/);
    assert.ok(html.includes(`data-preview="${paper.preview || paper.thumb}"`));
    assert.doesNotMatch(html, /<video|full\.mp4|full\.webp|small\.mp4|small\.webp/);
  }
  assert.match(thumb({thumb:'figure',preview:'preview'}), /src="img\/small.webp"/);
  assert.match(thumb({thumb:'figure'}), /src="img\/full.webp"/);
  assert.doesNotMatch(thumb({}), /<img|<video/);
});

test('Publication previews cancel fast scrolls and stop on hide, reduced motion and navigation', () => {
  const app=routeSetup();
  const {context}=app;
  let intersect, onVisibility, onMotion, media, disconnected=false;
  const motion={matches:false,addEventListener(_,fn){onMotion=fn;},removeEventListener(){onMotion=null;}};
  context.window.matchMedia=()=>motion;
  context.document.addEventListener=(_,fn)=>{onVisibility=fn;};
  context.document.removeEventListener=()=>{onVisibility=null;};
  const button={isConnected:true,dataset:{preview:'sample'},querySelector:()=>media,appendChild:m=>{media=m;}};
  context.document.createElement=tag=>({tagName:tag.toUpperCase(),style:{},setAttribute(){},
    play(){return Promise.resolve();},pause(){this.paused=true;},removeAttribute(){this.src='';},
    load(){},remove(){media=null;}});
  context.document.querySelectorAll=()=>[button];
  context.IntersectionObserver=context.window.IntersectionObserver=class {
    constructor(fn){intersect=visible=>fn([{target:button,isIntersecting:visible}]);}
    observe(){} disconnect(){disconnected=true;}
  };
  vm.runInContext("A.sample='img/test.mp4'; __pubPreviews=watchPublicationPreviews()",context);
  const advance=()=>{for(const [id,fn] of app.pending){app.pending.delete(id);fn();}};
  intersect(true);
  assert.equal(media,undefined);
  intersect(false);
  advance();
  assert.equal(media,undefined);
  intersect(true);
  advance();
  const video=media;
  assert.equal(video.src,'img/test.mp4');
  assert.ok(video.loop && video.muted && video.playsInline);
  context.document.hidden=true;
  onVisibility();
  assert.ok(video.paused && !video.src && !media);
  context.document.hidden=false;
  motion.matches=true;
  onVisibility();
  advance();
  assert.ok(!media);
  vm.runInContext("A.sample='img/test.webp'",context);
  motion.matches=false;
  onMotion();
  advance();
  assert.equal(media.tagName,'IMG');
  intersect(false);
  assert.ok(!media);
  intersect(true);
  vm.runInContext('__pubPreviews.disconnect()',context);
  advance();
  assert.ok(disconnected && !media && !onMotion && !onVisibility);
});

test('People cards include every interest and disclose extras with an accessible +N button', () => {
  const {context} = setup();
  const person = snapshot.people.find(p => p.name === 'Dohwan Ko');
  for (const count of [0, 1, 3, 4, 7]) {
    context.person = {...person, interests: Array.from({length: count}, (_, i) => `Interest ${i + 1} & <topic>`)};
    const html = vm.runInContext('personCard(person)', context);
    assert.equal((html.match(/class="chip soft(?: interest-extra)?"/g) || []).length, count);
    for (let i = 1; i <= count; i++) assert.ok(html.includes(`Interest ${i} &amp; &lt;topic&gt;`));
    assert.equal((html.match(/class="chip soft interest-extra"/g) || []).length, Math.max(0, count - 3));
    if (count > 3) {
      assert.ok(html.includes(`class="when-collapsed">+${count - 3}</span>`));
      assert.doesNotMatch(html, /class="when-expanded">[+−-]\d/);
      assert.match(html, /aria-expanded="false"/);
      assert.ok(html.includes(`aria-controls="p${person.id}-interests"`));
    } else assert.doesNotMatch(html, /interest-more/);
    assert.match(html, /Show papers/);
  }
  const page = vm.runInContext('peoplePage()', context);
  const card = page.match(new RegExp(`<article class="person" id="p${person.id}">([\\s\\S]*?)</article>`))[1];
  assert.ok(card.includes('Large Language Models'), 'The actual four-interest member must show the fourth entry');
});

function peopleGridFixture() {
  const classes = new Set();
  const metrics = {height: 450, photo: 300, width: 1000};
  const grid = {
    classList: {add: name => classes.add(name), remove: name => classes.delete(name)},
    getBoundingClientRect: () => ({width: metrics.width}),
    querySelector: () => ({}),
    querySelectorAll: selector => selector === '.person' ? cards : [],
  };
  const cards = [180, 100].map(fullBody => ({
    fullBody,
    style: {setProperty(name, value) { this[name] = value; }},
    getBoundingClientRect: () => ({height: metrics.height}),
    querySelector(selector) {
      return {getBoundingClientRect: () => ({height: selector === '.photo' ? metrics.photo : selector === '.foot' ? 38
        : classes.has('measure-bodies') ? this.fullBody : metrics.height - metrics.photo - 2})};
    },
  }));
  return {grid, cards, metrics, classes};
}

test('extra interests use only their own photo space and preserve the original row height', () => {
  const {context} = setup();
  const {grid, cards, metrics, classes} = peopleGridFixture();
  context.grid = grid;
  const fit = () => vm.runInContext('fitPeopleGrid(grid)', context);
  const heights = (expanded = true) => cards.map(card => expanded
    ? [card.style['--person-expanded-height'], card.style['--person-expanded-photo-height']]
    : [card.style['--person-height'], card.style['--person-photo-height']]);
  fit();
  assert.deepEqual(heights(false), [['450px', '300px'], ['450px', '300px']], 'Collapsed photos stay at their original size');
  assert.deepEqual(heights(), [['450px', '268px'], ['450px', '300px']]);
  fit();
  assert.deepEqual(heights(), [['450px', '268px'], ['450px', '300px']], 'Repeated fitting must not accumulate cropping');
  metrics.height = 400;
  metrics.photo = 250;
  fit();
  assert.deepEqual(heights(), [['400px', '218px'], ['400px', '250px']], 'Narrower cards must be measured again');
  cards[0].fullBody = 400;
  fit();
  assert.deepEqual(heights(), [['562px', '160px'], ['400px', '250px']], 'Only the overflowing card grows at the minimum photo height');
  assert.deepEqual([...classes], ['fitted'], 'Temporary measuring styles must be removed');
});

test('extra interests expand on card hover, keyboard focus or tap and collapse predictably', () => {
  const {context} = setup();
  const target = () => ({
    events: new Map(),
    addEventListener(event, handler) { this.events.set(event, handler); },
    removeEventListener(event) { this.events.delete(event); },
  });
  const card = target(), button = target(), classes = new Set();
  card.classList = {
    contains: name => classes.has(name),
    toggle: (name, on) => on ? classes.add(name) : classes.delete(name),
  };
  card.contains = node => node === button;
  button.closest = () => card;
  button.dataset = {count: '4'};
  button.attributes = {};
  button.setAttribute = (name, value) => { button.attributes[name] = value; };
  button.matches = () => true;
  context.button = button;
  const dispose = vm.runInContext('bindInterestDisclosure(button)', context);
  const expanded = () => button.attributes['aria-expanded'];
  card.events.get('pointerenter')({pointerType: 'mouse'});
  assert.equal(expanded(), 'true');
  assert.equal(classes.has('interests-hover'), true);
  card.events.get('pointerleave')({pointerType: 'mouse'});
  assert.equal(expanded(), 'false');
  assert.equal(classes.has('interests-hover'), false);
  card.events.get('pointerenter')({pointerType: 'touch'});
  assert.equal(expanded(), 'false', 'Touch must not get stuck in a hover state');
  button.events.get('click')();
  assert.equal(expanded(), 'true');
  button.events.get('click')();
  assert.equal(expanded(), 'false', 'The second tap closes the disclosure');
  card.events.get('focusin')({target: button});
  assert.equal(expanded(), 'true');
  card.events.get('focusout')({relatedTarget: button});
  assert.equal(expanded(), 'true', 'Moving focus inside the card keeps interests visible');
  card.events.get('focusout')({relatedTarget: null});
  assert.equal(expanded(), 'false');
  card.events.get('pointerenter')({pointerType: 'mouse'});
  let stopped = false;
  card.events.get('keydown')({key: 'Escape', stopPropagation() { stopped = true; }});
  assert.equal(expanded(), 'false');
  assert.equal(stopped, true);
  dispose();
  assert.equal(card.events.size + button.events.size, 0);
});

test('People refits on width and font changes and releases observers when leaving the tab', () => {
  const app = routeSetup();
  const {context} = app;
  const {grid, metrics} = peopleGridFixture();
  const originalQuery = context.document.querySelectorAll;
  context.document.querySelectorAll = selector => selector === '.people-grid' ? [grid] : originalQuery(selector);
  const frames = new Map(), fontEvents = new Map();
  let nextFrame = 0, observer, fontReady;
  context.requestAnimationFrame = callback => { const id = ++nextFrame; frames.set(id, callback); return id; };
  context.cancelAnimationFrame = id => frames.delete(id);
  context.window.removeEventListener = () => {};
  context.document.fonts = {
    ready: {then(callback) { fontReady = callback; }},
    addEventListener: (event, callback) => fontEvents.set(event, callback),
    removeEventListener: event => fontEvents.delete(event),
  };
  context.ResizeObserver = context.window.ResizeObserver = class {
    constructor(callback) { this.callback = callback; this.disconnected = false; observer = this; }
    observe(target) { assert.equal(target, grid); }
    disconnect() { this.disconnected = true; }
  };
  vm.runInContext('peopleAfter()', context);
  observer.callback([{target: grid, contentRect: {width: metrics.width}}]);
  assert.equal(frames.size, 0, 'Height-only changes must not schedule a resize loop');
  metrics.width = 700;
  observer.callback([{target: grid, contentRect: {width: metrics.width}}]);
  fontEvents.get('loadingdone')();
  assert.equal(frames.size, 1, 'Width and font events in the same frame should share one layout');
  const staleLayout = [...frames.values()][0];
  app.navigate('#/teaching');
  assert.equal(observer.disconnected, true);
  assert.equal(fontEvents.size, 0);
  assert.equal(vm.runInContext('__peopleCleanup', context), null);
  frames.clear();
  staleLayout();
  fontReady();
  assert.equal(frames.size, 0, 'Late callbacks must not schedule work after leaving People');
});

test('rapid navigation replaces content immediately and cancels the prior entry animation', () => {
  const app = routeSetup();
  app.navigate('#/home');
  assert.equal(app.animations.length, 0);
  assert.equal(app.nodes.main.focuses.length, 0);
  app.nodes.tabs.classList.add('open');
  app.navigate('#/people');
  assert.match(app.nodes.main.innerHTML, /<h1>People<\/h1>/);
  assert.equal(app.animations.length, 1);
  app.navigate('#/teaching');
  assert.match(app.nodes.main.innerHTML, /<h1>Teaching<\/h1>/);
  assert.equal(app.animations[0].cancelled, true);
  assert.equal(app.animations[1].cancelled, false);
  assert.equal(app.nodes.main.focuses.at(-1).preventScroll, true);
  assert.equal(app.nodes.tabs.classList.contains('open'), false);
  assert.equal(app.nodes.menubtn.attributes['aria-expanded'], 'false');
  assert.equal(app.links.find(a => a.dataset.p === 'teaching').attributes['aria-current'], 'page');
  assert.equal(app.links.find(a => a.dataset.p === 'people').attributes['aria-current'], undefined);
});

test('leaving a page clears its carousel timer and detaches its reveal observer', () => {
  const app = routeSetup({highlights: [{img: 'slide:0', caption: 'First'}, {img: 'slide:1', caption: 'Second'}]});
  app.navigate('#/home');
  assert.equal(app.timers.length, 1);
  const observer = app.observers[0];
  app.navigate('#/people');
  assert.deepEqual(app.clearedIntervals, [1]);
  assert.equal(observer.disconnected, true);
  assert.equal(app.context.window.__ctimer, null);
});

test('a superseded deep-link callback cannot scroll away from the newest route', () => {
  const app = routeSetup();
  const previous = app.target('old-target'), current = app.target('new-target');
  app.navigate('#/people?t=old-target');
  const staleCallback = app.scheduled[0];
  app.navigate('#/teaching?t=new-target');
  assert.equal(app.pending.size, 1);
  staleCallback();
  for (const callback of app.pending.values()) callback();
  assert.equal(previous.length, 0);
  assert.equal(current.length, 1);
  assert.equal(current[0].block, 'start');
});

test('publication filters preserve the supplied order across years', () => {
  const app = routeSetup();
  vm.runInContext(`D.pubs = [2023, 2026, 2023].map((year, i) => ({
    ...D.pubs[0], id: i + 1, year
  }))`, app.context);
  app.navigate('#/publications');
  const paperIds = () => [...app.nodes.plist.innerHTML.matchAll(/id="pub(\d+)"/g)].map(m => m[1]);
  assert.deepEqual(paperIds(), ['1', '2', '3']);
  vm.runInContext("PF.year='2023'; renderPubs()", app.context);
  assert.deepEqual(paperIds(), ['1', '3']);
});

test('deep-linked papers clear the header and toolbar without competing entry motion', () => {
  const app = routeSetup();
  app.navigate('#/home');
  const calls = app.target('pub19');
  const target = app.nodes.pub19;
  target.classList.add('rv', 'in');
  app.nodes.toolbar = {getBoundingClientRect: () => ({height: 120})};
  app.navigate('#/publications?t=pub19');
  for (const callback of app.pending.values()) callback();
  assert.equal(target.style.scrollMarginTop, '212px');
  assert.equal(target.classList.contains('rv'), false);
  assert.equal(target.classList.contains('in'), false);
  assert.equal(app.observers.at(-1).unobserved.includes(target), true);
  assert.equal(calls.length, 1);
  assert.equal(calls[0].block, 'start');
  assert.equal(app.animations.length, 0);
});

test('reduced-motion navigation skips animation and smooth target scrolling', () => {
  const app = routeSetup({reduced: true});
  const target = app.target('selected-paper');
  app.navigate('#/home');
  app.navigate('#/people?t=selected-paper');
  for (const callback of app.pending.values()) callback();
  assert.match(app.nodes.main.innerHTML, /<h1>People<\/h1>/);
  assert.equal(app.animations.length, 0);
  assert.equal(app.observers.length, 0);
  assert.equal(target[0].behavior, 'instant');
  assert.equal(app.nodes['selected-paper'].style.scrollMarginTop, '92px');
  assert.equal(app.nodes.main.focuses.at(-1).preventScroll, true);
});

test('unsupported animations and unknown routes still render synchronously', () => {
  const app = routeSetup({animation: false});
  app.navigate('#/people');
  app.navigate('#/unknown');
  assert.match(app.nodes.main.innerHTML, /<h2>About<\/h2>/);
  assert.equal(app.animations.length, 0);
  assert.equal(app.links.find(a => a.dataset.p === 'home').attributes['aria-current'], 'page');
});

test('choosing the current mobile page restores focus after closing its menu', () => {
  const app = routeSetup();
  app.navigate('#/home');
  app.nodes.tabs.classList.add('open');
  app.context.navEvent = {target: {closest: () => ({hash: '#/home'})}};
  vm.runInContext('onNavClick(navEvent)', app.context);
  assert.equal(app.nodes.tabs.classList.contains('open'), false);
  assert.equal(app.nodes.menubtn.focuses.length, 1);
  vm.runInContext('onNavClick(navEvent)', app.context);
  assert.equal(app.nodes.menubtn.focuses.length, 1, 'desktop clicks must not focus the hidden menu button');
});

test('empty Highlights still renders News without a carousel', () => {
  const {context} = setup();
  const output = vm.runInContext('homePage()', context);
  assert.match(output, />News</);
  assert.doesNotMatch(output, /id="carousel"/);
});

test('Home loops each local collaborator logo once per set, with accessible names only on the first copy', () => {
  const {context} = setup();
  const home = vm.runInContext('homePage()', context);
  const rows = [...home.matchAll(/<div class="collab-set">(.*?)<\/div>\s*<div class="collab-set" aria-hidden="true">(.*?)<\/div>/g)];
  assert.equal(rows.length, 3);
  const groups = rows.map(([, logos, copy]) => {
    assert.equal(copy, logos);
    return [...logos.matchAll(/<img src="assets\/collaborators\/([^"]+)" alt="([^"]+)"/g)].map(match => match[1]);
  });
  const assets = fs.readdirSync(path.join(root, 'assets/collaborators')).filter(file => file.endsWith('.png'));
  assert.deepEqual(groups.flat().sort(), assets.sort());
  const [us, korea, institutions] = groups.map(group => group.map(file => path.basename(file, '.png')));
  assert.deepEqual(us, ['meta', 'google', 'amazon', 'nvidia', 'adobe', 'snap-inc', 'nec-labs-america']);
  assert.deepEqual(korea.slice(0, 6), ['hyundai-mobis', 'kt', 'samsung-electronics',
    'samsung-electro-mechanics', 'hyundai', 'lg-electronics']);
  assert.deepEqual(korea.slice(6), ['kakao-brain', 'naver-clova', 'hanwha-vision', 'naver-map']);
  assert.deepEqual(institutions.slice(0, 9), ['nier', 'msit', 'mss',
    'korea-university', 'seoul-national-university', 'uw-madison',
    'ku-anam-hospital', 'ku-guro-hospital', 'ku-ansan-hospital']);
});

test('Logo motion can be paused and resumed even when Highlights is empty', () => {
  const {context, nodes} = setup();
  let paused = false;
  nodes['collab-logos'] = {classList: {toggle(name) {
    assert.equal(name, 'paused');
    return paused = !paused;
  }}};
  vm.runInContext('homeAfter()', context);
  const toggle = nodes['collab-toggle'];
  toggle.onclick();
  assert.equal(paused, true);
  assert.equal(toggle['aria-label'], 'Resume logo animation');
  toggle.onclick();
  assert.equal(paused, false);
  assert.equal(toggle['aria-label'], 'Pause logo animation');
});

test('Show all displays every news item even without Highlights', () => {
  const {context, nodes, timers} = setup();
  vm.runInContext('homeAfter()', context);
  assert.equal(timers.length, 0);
  assert.equal(typeof nodes.morenews.onclick, 'function');
  let removed = false;
  nodes.morenews.onclick({target: {remove: () => {removed = true;}}});
  assert.match(nodes.newslist.innerHTML, /Third/);
  assert.equal(removed, true);
});

test('a populated carousel still advances and wraps its caption', () => {
  const {context, nodes, timers} = setup({highlights: [
    {img: 'slide:0', caption: 'First slide'}, {img: 'slide:1', caption: 'Second slide'},
  ]});
  assert.match(vm.runInContext('homePage()', context), /First slide/);
  vm.runInContext('homeAfter()', context);
  assert.equal(timers.length, 1);
  nodes.cnext.onclick();
  assert.equal(nodes.ccap.textContent, 'Second slide');
  assert.equal(nodes.cidx.textContent, '2 / 2');
  nodes.cnext.onclick();
  assert.equal(nodes.ccap.textContent, 'First slide');
});

test('MLV TV keeps mixed publication order and only marks recent videos NEW', () => {
  const {context} = setup();
  const videos = [
    {title:'New lab upload', date:'2026-12-03', auto:true, new:true},
    {title:'Guest talk', date:'2026-12-02', auto:false},
    {title:'Old lab upload', date:'2021-01-01', auto:true},
  ];
  const html = vm.runInContext('D.videos = ' + JSON.stringify(videos) + '; tvPage()', context);
  assert.match(html, /New lab upload.*>NEW<.*2026-12-03.*Guest talk.*2026-12-02.*Old lab upload.*2021-01-01/s);
  assert.equal((html.match(/>NEW</g) || []).length, 1);
  assert.equal((html.match(/loading="lazy"/g) || []).length, 3);
});

test('zero NEW count hides all badges', () => {
  const {context} = setup({site: {home_new_count: 0}});
  assert.doesNotMatch(vm.runInContext('D.news.map(newsRow).join("")', context), />NEW</);
});

test('positive NEW count limits badges to the newest items', () => {
  const {context} = setup({site: {home_new_count: 2}});
  const output = vm.runInContext('D.news.map(newsRow).join("")', context);
  assert.equal((output.match(/>NEW</g) || []).length, 2);
  assert.doesNotMatch(output, /Third<span/);
});

test('News segments render native color, bold, links, line breaks and appended links', () => {
  const {context} = setup({site: {home_new_count: 0}});
  context.news = {date: '2026-10-29', md: 'Legacy search text', segments: [
    {text: 'Seven', bold: true, color: 'red', href: 'https://example.org/news'},
    {text: ' papers accepted.\n', bold: false, color: 'default', href: ''},
    {text: 'Paper', bold: false, color: 'blue_background', href: '/paper'},
    {text: ' Contact', bold: false, color: 'default', href: 'mailto:lab@example.org'},
    {text: ' Details', bold: false, color: 'default', href: '#/news'},
  ]};
  const output = vm.runInContext('newsRow(news, 0)', context);
  assert.match(output, /<span class="notion-color-red"><strong>Seven<\/strong><\/span>/);
  assert.match(output, /href="https:\/\/example.org\/news"/);
  assert.match(output, /papers accepted\.<br>/);
  assert.match(output, /notion-color-blue_background/);
  assert.match(output, /href="\/paper"/);
  assert.match(output, /href="mailto:lab@example.org"/);
  assert.match(output, /href="#\/news"/);
  assert.doesNotMatch(output, /Legacy search text|>NEW</);
});

test('NeurIPS announcement emphasizes only Seven without mutating source styles or links', () => {
  const {context} = setup();
  const sentence = 'Seven papers (5 main, 1 eval&dataset track, 1 workshop) got accepted at NeurIPS 2026. Congrats to all the coauthors!';
  context.news = {date: '2026-09-26', md: sentence, segments: [
    {text: 'Seven papers', bold: false, color: 'red', href: '/announcement'},
    {text: sentence.slice(12), bold: false, color: 'default', href: ''},
  ]};
  const before = JSON.stringify(context.news);
  const output = vm.runInContext('newsText(news)', context);
  assert.match(output, /<a href="\/announcement"><span class="notion-color-blue"><strong>Seven<\/strong><\/span><\/a>/);
  assert.match(output, /<a href="\/announcement"> papers<\/a>/);
  assert.doesNotMatch(output, /notion-color-red/);
  assert.equal(output.replace(/<[^>]*>/g, '').replace(/&amp;/g, '&'), sentence);
  assert.equal(JSON.stringify(context.news), before);
  context.news.date = '2025-09-26';
  assert.doesNotMatch(vm.runInContext('newsText(news)', context), /<strong>|notion-color-blue/);
  context.news.date = '2026-09-26';
  context.news.segments[1].text = ' accepted elsewhere.';
  assert.doesNotMatch(vm.runInContext('newsText(news)', context), /<strong>|notion-color-blue/);
  context.news = {date: '2026-09-26', md: sentence};
  assert.match(vm.runInContext('newsText(news)', context), /^<span class="notion-color-blue"><strong>Seven<\/strong><\/span> papers/);
});

test('News preserves existing Markdown rendering for old snapshots and empty segments', () => {
  const {context} = setup({site: {home_new_count: 0}});
  for (const segments of [undefined, [], null]) {
    context.news = {date: '2026-10-29', md: '**Seven** papers [accepted](/news)\nNext line', segments};
    assert.equal(vm.runInContext('newsRow(news, 0)', context),
      '<li><time>2026-10-29</time><p><strong>Seven</strong> papers <a href="/news" target="_blank" rel="noopener">accepted</a><br>Next line</p></li>');
  }
});

test('News allows only safe structured hrefs and escapes their attribute contents', () => {
  const {context} = setup({site: {home_new_count: 0}});
  const safe = ['https://example.org/a?x=1&y=2', 'HTTP://example.org', 'mailto:lab@example.org',
    '/news', './news', '../news', 'news/paper', '#/news', '?year=2026',
    'https://example.org/\" onmouseover=\"evil()'];
  const unsafe = ['javascript:alert(1)', 'JaVaScRiPt:alert(1)', 'data:text/html,<script>evil()</script>',
    'vbscript:evil()', 'file:///etc/passwd', '//evil.example/path', '\\\\evil.example', '/\\evil.example',
    'java\nscript:alert(1)', '\u0000javascript:evil()', 'https://example.org/\u0001',
    {href: 'https://example.org'}];
  for (const href of safe) {
    context.news = {date: '', md: '', segments: [{text: 'Link', bold: false, color: 'default', href}]};
    const output = vm.runInContext('newsRow(news, 0)', context);
    assert.match(output, /<a href="/, String(href));
    assert.doesNotMatch(output, /" onmouseover="/);
    if (href.includes('&')) assert.match(output, /x=1&amp;y=2/);
  }
  for (const href of unsafe) {
    context.news = {date: '', md: '', segments: [{text: 'Link', bold: false, color: 'default', href}]};
    const output = vm.runInContext('newsRow(news, 0)', context);
    assert.match(output, />Link</, String(href));
    assert.doesNotMatch(output, /<a\b/, String(href));
  }
});

test('News escapes markup and ignores injected or malformed color and bold values', () => {
  const {context} = setup({site: {home_new_count: 0}});
  context.news = {date: '2026-10-29', md: '', segments: [
    {text: '<img src=x onerror="evil()"> & text', bold: true,
      color: 'red\" style=\"color:transparent', href: 'javascript:evil()'},
    {text: 'plain', bold: 'false', color: {value: 'red'}, href: ''},
  ]};
  const output = vm.runInContext('newsRow(news, 0)', context);
  assert.match(output, /<strong>&lt;img src=x onerror=&quot;evil\(\)&quot;&gt; &amp; text<\/strong>/);
  assert.doesNotMatch(output, /<img|style=|<a\b|<strong>plain|notion-color-\[object/);
});

test('News renders every supported Notion text and background color through a fixed class', () => {
  const {context} = setup({site: {home_new_count: 0}});
  const names = ['gray', 'brown', 'orange', 'yellow', 'green', 'blue', 'purple', 'pink', 'red'];
  for (const color of [...names, ...names.map(name => name + '_background')]) {
    context.news = {date: '', md: '', segments: [{text: 'Color', bold: false, color, href: ''}]};
    const output = vm.runInContext('newsRow(news, 0)', context);
    assert.match(output, new RegExp(`<span class="notion-color-${color}">Color</span>`));
    const rule = template.match(new RegExp(`\\.news \\.notion-color-${color}\\{([^}]+)\\}`));
    assert.ok(rule, `Rendered color ${color} needs a stylesheet rule`);
    assert.match(rule[1], color.endsWith('_background') ? /background:/ : /color:/);
  }
});

test('Collaboration colors mixed institution names while preserving source text and separators', () => {
  const {context} = setup();
  const collab = 'Google / MICROSOFT, Amazon & University of Wisconsin–Madison';
  context.paper = {...snapshot.pubs[0], collab};
  const output = vm.runInContext('pubRow(paper)', context);
  const line = output.match(/<div class="note">Collaboration with ([\s\S]*?)<\/div>/)[1];
  assert.match(line, /class="collab-name collab-google"/);
  assert.match(line, /class="collab-name collab-microsoft"/);
  assert.match(line, /class="collab-name collab-amazon">Amazon<\/span>/);
  assert.match(line, /class="collab-name collab-wisconsin">University of Wisconsin–Madison<\/span>/);
  assert.equal(line.replace(/<[^>]*>/g, '').replace(/&amp;/g, '&'), collab);
});

test('Publications highlight TwelveLabs and Hyundai Mobis separately on the same line', () => {
  const {context} = setup();
  const collab = 'TwelveLabs, Hyundai Mobis';
  context.paper = {...snapshot.pubs[0], collab};
  const output = vm.runInContext('pubRow(paper)', context);
  assert.ok(output.includes('Collaboration with <span class="collab-name collab-twelvelabs">TwelveLabs</span>, <span class="collab-name collab-hyundai-mobis">Hyundai Mobis</span>'));
  assert.ok(template.includes('.pub .collab-twelvelabs{color:#8561C8}'));
  assert.ok(template.includes('.pub .collab-hyundai-mobis{color:#D80028}'));
  assert.equal(vm.runInContext("collaborationText('HYUNDAI MOBIS')", context),
    '<span class="collab-name collab-hyundai-mobis">HYUNDAI MOBIS</span>');
  assert.doesNotMatch(vm.runInContext("collaborationText('Hyundai Motor, Hyundai MobisX')", context), /collab-name/);
  context.news = {md: collab};
  assert.equal(vm.runInContext('newsText(news)', context),
    '<span class="collab-name collab-twelvelabs">TwelveLabs</span>, Hyundai Mobis');
});

test('Publication collaborations display Hanwha Vision in English without rewriting other text', () => {
  const {context} = setup();
  for (const name of ['한화비전', '한화 비전', 'Hanwha Vision', 'HANWHA VISION']) {
    context.paper = {...snapshot.pubs[0], title: '한화비전', collab: 'KT, ' + name + ' & Other Lab'};
    const output = vm.runInContext('pubRow(paper)', context);
    assert.ok(output.includes('Collaboration with <span class="collab-name collab-kt">KT</span>, <span class="collab-name collab-hanwha">Hanwha Vision</span> &amp; Other Lab'));
    assert.ok(output.includes('>한화비전<'));
  }
  context.value = '한화비전연구소, https://example.org/한화비전, 한화비전@example.org';
  assert.equal(vm.runInContext('collaborationText(value)', context), context.value);
  context.news = {md: '한화비전 / Hanwha Vision'};
  assert.equal(vm.runInContext('newsText(news)', context), context.news.md);
});

test('Google and Microsoft have multiple text colors and an accessible full-word name', () => {
  const {context} = setup();
  for (const [word, groups] of [['Google', ['G', 'o', 'o', 'g', 'l', 'e']],
                               ['MICROSOFT', ['MIC', 'RO', 'SO', 'FT']]]) {
    context.paper = {...snapshot.pubs[0], collab: word};
    const output = vm.runInContext('pubRow(paper)', context);
    const line = output.match(/<div class="note">Collaboration with ([\s\S]*?)<\/div>/)[1];
    assert.ok(line.includes(`aria-label="${word}"`), 'Assistive technology needs the unsplit source name');
    assert.match(line, /role="img"/);
    const coloredParts = [...line.matchAll(/<span class="([^\"]+)">([^<]+)<\/span>/g)];
    assert.deepEqual(coloredParts.map(part => part[2]), groups);
    assert.equal(new Set(coloredParts.map(part => part[1])).size, 4);
    if (word === 'Google') {
      assert.equal(coloredParts[0][1], coloredParts[3][1]);
      assert.equal(coloredParts[1][1], coloredParts[5][1]);
    }
    assert.equal(line.replace(/<[^>]*>/g, ''), word);
  }
});

test('Collaboration colors the institutions and complete phrases from the prior-site examples', () => {
  const {context} = setup();
  const cases = [
    ['Meta', 'meta'], ['UNIST', 'unist'], ['Korea Univ.', 'korea'], ['Korea University', 'korea'],
    ['TwelveLabs', 'twelvelabs'], ['Adobe', 'adobe'], ['Seoul National Univ.', 'seoul'],
    ['Seoul National University', 'seoul'], ['Snapchat', 'snapchat'],
    ['Amazon AGI team', 'amazon'], ['Amazon Inc', 'amazon'],
  ];
  context.paper = {...snapshot.pubs[0], collab: cases.map(([name]) => name).join(' / ')};
  const output = vm.runInContext('pubRow(paper)', context);
  for (const [name, color] of cases) {
    assert.ok(output.includes(`class="collab-name collab-${color}">${name}</span>`), name);
  }
  context.paper = {...snapshot.pubs[0], collab: 'Google Cloud AI'};
  const google = vm.runInContext('pubRow(paper)', context);
  assert.match(google, /class="collab-name collab-charcoal"> Cloud AI<\/span>/);
  const line = google.match(/<div class="note">Collaboration with ([\s\S]*?)<\/div>/)[1];
  assert.equal(line.replace(/<[^>]*>/g, ''), 'Google Cloud AI');
});

test('Collaboration recognizes Wisconsin aliases and avoids unrelated word substrings', () => {
  const {context} = setup();
  const aliases = ['University of Wisconsin-Madison', 'University of Wisconsin–Madison',
    'Univ. of Wisconsin-Madison', 'Univ. of Wisconsin–Madison', 'Wisconsin-Madison',
    'Wisconsin–Madison', 'UW-Madison', 'uw–madison'];
  context.paper = {...snapshot.pubs[0], collab: aliases.join('; ')};
  const output = vm.runInContext('pubRow(paper)', context);
  assert.equal((output.match(/class="collab-name collab-wisconsin"/g) || []).length, aliases.length);
  for (const alias of aliases) assert.ok(output.includes('>' + alias + '</span>'), alias);
  context.paper = {...snapshot.pubs[0], collab: 'Googleplex Microsoft365 Amazonia XUW-Madison UW-Madisonian _Google Google_ éAmazon Amazoné 한국Google Google한국 Metadata UNISTed Korea Universitypress TwelveLabsX AdobeX Snapchatters'};
  assert.doesNotMatch(vm.runInContext('pubRow(paper)', context), /class="collab-name/);
});

test('Institution aliases include new collaborators and optional Univ punctuation', () => {
  const {context} = setup();
  const cases = [['KIST','kist'],['Univ. of Florida','florida'],['University of Florida','florida'],
    ['KT','kt'],['NUIST','nuist'],['Seoul National Univ','seoul'],['Seoul National Univ.','seoul']];
  context.value = cases.map(([name])=>name).join(', ');
  const output = vm.runInContext('collaborationText(value)', context);
  for(const [name,color] of cases) assert.ok(output.includes(`class="collab-name collab-${color}">${name}</span>`),name);
  assert.equal(output.replace(/<[^>]*>/g,''),context.value);
  context.value = 'KISTI KTX NUISTed University of FloridaX Seoul National Universitypress Meta+foo@example.com Google@example.com';
  assert.doesNotMatch(vm.runInContext('collaborationText(value)',context),/collab-name/);
});

test('News colors every current corporate alias while preserving Markdown links and literal markup', () => {
  const {context} = setup();
  context.news = {md:'**Snap Inc.** / Adobe Research / Meta / [Google](https://google.com/a?x=1&y=2) / NEC Lab America / Naver AI Lab / Amazon / KakaoBrain / DeepMind / Facebook. Amazonian <img alt="Google"> https://Google.com'};
  const output = vm.runInContext('newsText(news)',context);
  for(const color of ['snapchat','adobe','meta','google','nec','naver','amazon','kakao','deepmind','facebook']) {
    assert.match(output,new RegExp(`class="collab-name collab-${color}"`));
  }
  assert.match(output, /href="https:\/\/google.com\/a\?x=1&amp;y=2"/);
  assert.match(output, /Amazonian &lt;img alt=&quot;Google&quot;&gt;/);
  assert.doesNotMatch(output, /<img|collab-amazon">Amazonian/);
  assert.match(output, /href="https:\/\/Google.com"[^>]*>Google.com<\/a>/);
});

test('News recognizes a company across Notion segments without losing links or surrounding styles', () => {
  const {context} = setup();
  context.news = {segments:[
    {text:'At ',color:'red',bold:true},
    {text:'Goo',color:'red',href:'https://google.com'},
    {text:'gle',color:'green_background',href:'https://google.com'},
    {text:' & Meta',color:'purple',bold:false},
  ]};
  const before=JSON.stringify(context.news);
  const output=vm.runInContext('newsText(news)',context);
  assert.match(output, /notion-color-red"><strong>At <\/strong>/);
  assert.match(output, /notion-color-green_background/);
  assert.match(output, /collab-google-gold">o<\/span>/);
  assert.match(output, /collab-google-green">l<\/span>/);
  assert.match(output, /collab-name collab-meta">Meta<\/span>/);
  assert.equal((output.match(/href="https:\/\/google.com"/g)||[]).length,2);
  assert.equal(output.replace(/<[^>]*>/g,'').replace(/&amp;/g,'&'),'At Google & Meta');
  assert.equal(JSON.stringify(context.news),before);
  context.news={md:'Goo\ngle'};
  assert.doesNotMatch(vm.runInContext('newsText(news)',context), /collab-name/);
});

test('Collaboration escapes HTML and applies colors only to collaboration text', () => {
  const {context} = setup();
  context.paper = {...snapshot.pubs[0], title: 'Google Microsoft Amazon UW-Madison',
    authors: 'Google, Amazon', venue: 'Microsoft', note: 'UW-Madison',
    collab: '<img alt="Google" src=x onerror="evil()"> Amazon & Other Lab'};
  const output = vm.runInContext('pubRow(paper)', context);
  const line = output.match(/<div class="note">Collaboration with ([\s\S]*?)<\/div>/)[1];
  assert.match(line, /&lt;img alt=&quot;Google&quot; src=x onerror=&quot;evil\(\)&quot;&gt;/);
  assert.match(line, /class="collab-name collab-amazon">Amazon<\/span> &amp; Other Lab/);
  assert.doesNotMatch(output.replace(/<div class="note">Collaboration with [\s\S]*?<\/div>/, ''), /class="collab-name/);
  assert.doesNotMatch(line, /<img|collab-google/);
});

test('Collaboration colors define every group and retain contrast outside the requested vivid accents', () => {
  const {context} = setup();
  context.paper = {...snapshot.pubs[0], collab: 'Google Cloud AI Microsoft Amazon UW-Madison Meta UNIST Korea Univ. TwelveLabs Hyundai Mobis Adobe Seoul National Univ. Snapchat KIST Univ. of Florida KT NUIST NEC Naver KakaoBrain DeepMind Facebook Hanwha Vision'};
  const output = vm.runInContext('pubRow(paper)', context);
  const line = output.match(/<div class="note">Collaboration with ([\s\S]*?)<\/div>/)[1];
  const names = [...line.matchAll(/<span class="(?:collab-name )?(collab-[a-z-]+)">[^<]+<\/span>/g)].map(match => match[1]);
  assert.ok(names.length >= 20, 'Every single-color name and multicolor group should receive a color');
  // Preserve vivid brand accents; the remaining palette retains the existing contrast floor.
  const vividAccents = new Set(['collab-google-gold', 'collab-microsoft-gold', 'collab-amazon', 'collab-snapchat', 'collab-kist', 'collab-kt', 'collab-naver', 'collab-kakao']);
  for (const name of names) {
    const rule = template.match(new RegExp(`\\.pub \\.${name}\\{color:(#[0-9a-f]{6})\\}`, 'i'));
    assert.ok(rule, `${name} must define a text color`);
    if (vividAccents.has(name)) continue;
    const channels = rule[1].slice(1).match(/../g).map(hex => parseInt(hex, 16) / 255)
      .map(value => value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4);
    const luminance = channels[0] * 0.2126 + channels[1] * 0.7152 + channels[2] * 0.0722;
    assert.ok(1.05 / (luminance + 0.05) >= 4.5, `${name} must be readable on white`);
  }
});

test('editable lab and contact values reach the banners as escaped text', () => {
  const {context} = setup({site: {lab_name: 'Example <Lab>', address_en: 'New <Building>\nStreet'}});
  assert.match(vm.runInContext('homePage()', context), /Example &lt;Lab&gt;/);
  assert.match(vm.runInContext('contactPage()', context), /New &lt;Building&gt;/);
});

test('publication citation does not repeat presentation details it already contains', () => {
  const {context} = setup();
  context.paper = {...snapshot.pubs.find(p => p.id === 19),
    venue: 'AAAI, 2026. (Oral presentation, ~top 5%)',
    presentation: 'Oral presentation, ~top 5%', badge: 'Oral'};
  const output = vm.runInContext('pubRow(paper)', context).replace(/<[^>]*>/g, '');
  assert.equal((output.match(/Oral presentation, ~top 5%/g) || []).length, 1);
});

test('publication citation retains presentation details absent from the venue', () => {
  const {context} = setup();
  context.paper = {...snapshot.pubs.find(p => p.id === 19),
    venue: 'AAAI, 2026.', presentation: 'Oral presentation, ~top 5%', badge: 'Oral'};
  const output = vm.runInContext('pubRow(paper)', context).replace(/<[^>]*>/g, '');
  assert.match(output, /AAAI, 2026\./);
  assert.equal((output.match(/Oral presentation, ~top 5%/g) || []).length, 1);
});

function callVenue(renderer, overrides) {
  const {context} = setup();
  context.paper = {...snapshot.pubs[0], type: 'Conference', year: 2026,
    venue_short: '', venue: '', ...overrides};
  assert.equal(typeof context[renderer], 'function', `${renderer} must render the new venue treatment`);
  const before = JSON.stringify(context.paper);
  const output = vm.runInContext(`${renderer}(paper)`, context);
  assert.equal(JSON.stringify(context.paper), before, 'Rendering must not change the source publication');
  return output;
}

function visibleText(html) {
  return html.replace(/<[^>]*>/g, '').replace(/&quot;/g, '"').replace(/&#39;|&#x27;/g, "'")
    .replace(/&gt;/g, '>').replace(/&lt;/g, '<').replace(/&amp;/g, '&');
}

test('venue recognition distinguishes all requested acronyms, including ACL within NAACL', () => {
  for (const label of ['NeurIPS', 'ICCV', 'ECCV', 'AAAI', 'CVPR', 'ICLR', 'ICML', 'WACV',
                       'IJCV', 'EMNLP', 'ACL', 'NAACL']) {
    const actual = callVenue('publicationVenue', {venue_short: label.toLowerCase(), venue: `${label}, 2026.`});
    assert.equal(actual?.key, label.toLowerCase(), label);
    assert.equal(actual.label, label, 'The badge should use the familiar canonical abbreviation');
    assert.equal(actual.workshop, false);
  }
});

test('venue acronym matching does not color substrings of unrelated words', () => {
  for (const text of ['ACL2', 'NAACLish', 'XICLR', 'CVPRnet', '_ICML', 'ICML_', 'éACL', 'ACLé', '한국ACL', 'ACL한국']) {
    assert.equal(callVenue('publicationVenue', {venue_short: text, venue: `${text}, 2026.`}), null, text);
    assert.doesNotMatch(callVenue('venueCitation', {venue_short: text, venue: `${text}, 2026.`}), /venue-acronym/);
  }
});

test('workshop variants keep their parent venue and remain visibly marked as workshops', () => {
  const cases = [
    ['NeurIPSW', 'neurips'], ['CVPRW', 'cvpr'], ['ECCVW', 'eccv'], ['EMNLPW', 'emnlp'],
    ['ICCV Workshop', 'iccv'], ['WACV Workshops', 'wacv'], ['ACL-W', 'acl'], ['NAACL-W', 'naacl'],
  ];
  for (const [short, key] of cases) {
    const paper = {venue_short: short, venue: `${short}, 2026.`};
    const actual = callVenue('publicationVenue', paper);
    assert.equal(actual?.key, key, short);
    assert.equal(actual.workshop, true, short);
    const badge = visibleText(callVenue('venueBadge', paper));
    assert.match(badge, /Workshop/i, `${short} must not appear to be a main-conference paper`);
    assert.match(badge, /2026/);
  }
  for (const full of ['Computer Vision and Pattern Recognition Workshop (CVPR), 2026.',
                      'Computer Vision and Pattern Recognition (CVPR), Workshops, 2026.']) {
    const paper = {venue_short: 'CVPR', venue: full};
    assert.equal(callVenue('publicationVenue', paper).workshop, true, full);
    const badge = visibleText(callVenue('venueBadge', paper));
    assert.match(badge, /CVPR/);
    assert.match(badge, /2026/);
    assert.match(badge, /Workshop/);
  }
});

test('preprints and unknown venues retain neutral escaped text without conference logos', () => {
  for (const paper of [
    {type: 'Preprint', venue_short: 'arXiv', venue: 'arXiv preprint, submitted to NeurIPS.'},
    {type: 'Preprint', venue_short: 'NeurIPS', venue: 'NeurIPS preprint, 2026.'},
    {venue_short: 'New <Venue>', venue: 'New <Venue> & "Meeting", 2026.'},
  ]) {
    assert.equal(callVenue('publicationVenue', paper), null);
    const citation = callVenue('venueCitation', paper);
    assert.equal(visibleText(citation), paper.venue);
    assert.doesNotMatch(citation, /venue-acronym|<img\b|<Venue>/);
    const badge = callVenue('venueBadge', paper);
    assert.doesNotMatch(badge, /<img\b|venue-acronym|<Venue>/);
    assert.ok(visibleText(badge).includes(paper.venue_short));
  }
});

test('the publication type identifies a workshop even when its venue text omits that word', () => {
  const paper = {type: 'Workshop', venue_short: 'CVPR', venue: 'CVPR, 2026.'};
  const venue = callVenue('publicationVenue', paper);
  assert.equal(venue.key, 'cvpr');
  assert.equal(venue.workshop, true);
  assert.match(visibleText(callVenue('venueBadge', paper)), /Workshop/);
});

test('known venue badges retain Findings, track and named-workshop qualifiers', () => {
  for (const [short, expectedLabel, workshop] of [
    ['emnlp Findings', 'EMNLP Findings', false],
    ['NeurIPS Datasets and Benchmarks', 'NeurIPS Datasets and Benchmarks', false],
    ['CVPR ECV Workshop', 'CVPR ECV', true],
  ]) {
    const paper = {venue_short: short, venue: `${short}, 2026.`};
    const venue = callVenue('publicationVenue', paper);
    assert.equal(venue.label, expectedLabel, 'Matching a parent venue must not discard the specific track');
    assert.equal(venue.workshop, workshop);
    const badge = visibleText(callVenue('venueBadge', paper));
    assert.ok(badge.includes(expectedLabel), short);
    assert.match(badge, /2026/);
    if (workshop) assert.equal((badge.match(/Workshop/g) || []).length, 1);
  }
});

test('recognized venue qualifiers are escaped rather than interpreted as badge HTML', () => {
  const paper = {venue_short: 'CVPR <img onerror=x>', venue: 'CVPR, 2026.'};
  const badge = callVenue('venueBadge', paper);
  assert.match(badge, /CVPR &lt;img onerror=x&gt;/);
  assert.ok(visibleText(badge).includes(paper.venue_short));
  assert.doesNotMatch(badge, /<[^>]+\bonerror\s*=/i);
});

test('citation highlighting preserves escaped source text and emphasizes only the acronym', () => {
  const venue = 'Advances in Neural Information Processing Systems (NeurIPS), 2026. (accepted) & <img src=x onerror="evil()">';
  const output = callVenue('venueCitation', {venue_short: 'NeurIPS', venue});
  assert.equal(visibleText(output), venue);
  const emphasized = [...output.matchAll(/<strong\b[^>]*>([\s\S]*?)<\/strong>/g)];
  assert.deepEqual(emphasized.map(match => match[1]), ['NeurIPS']);
  assert.match(output, /<strong class="venue-acronym" style="color:[^"]+">NeurIPS<\/strong>/);
  assert.match(output, /&amp; &lt;img src=x onerror=&quot;evil\(\)&quot;&gt;/);
  assert.doesNotMatch(output, /<img\b|<script\b|<svg\b/);
});

test('the known short venue disambiguates other conference names in its citation', () => {
  const venue = 'Nations of the Americas Chapter of ACL (NAACL), with ACL cooperation, 2026.';
  const output = callVenue('venueCitation', {venue_short: 'NAACL', venue});
  assert.equal(visibleText(output), venue);
  assert.deepEqual([...output.matchAll(/<strong\b[^>]*>(.*?)<\/strong>/g)].map(match => match[1]), ['NAACL']);
  assert.doesNotMatch(output, />ACL<\/strong>/);
});

test('venue badges preserve the conference and year without displaying logos', () => {
  for (const venue of ['NeurIPS', 'ICCV', 'ECCV', 'AAAI', 'CVPR', 'ICLR', 'ICML', 'WACV',
                       'IJCV', 'EMNLP', 'ACL', 'NAACL']) {
    for (const year of [2020, 2025, 2026]) {
      const badge = callVenue('venueBadge', {venue_short: venue, year});
      assert.doesNotMatch(badge, /<img\b/);
      assert.match(visibleText(badge), new RegExp(`${venue}\\s+${year}`));
    }
  }
});

test('publication badges omit logos and keep awards to the venue right', () => {
  const {context} = setup();
  context.paper = {...snapshot.pubs[0], venue_short: 'NeurIPS',
    venue: 'Advances in Neural Information Processing Systems (NeurIPS), 2026.',
    badge: 'Oral', presentation: 'Oral presentation', thumb: '', year: 2026};
  const output = vm.runInContext('pubRow(paper)', context);
  const meta = output.match(/<div class="pub-meta">([\s\S]*?)<\/div>/)[1];
  const citation = output.match(/<div class="venue">([\s\S]*?)<\/div>/)[1];
  assert.doesNotMatch(meta, /<img\b/);
  assert.ok(meta.indexOf('pub-venue') < meta.indexOf('pub-distinction'), 'Award must follow its venue in the same visual row');
  assert.match(meta, />Oral<\/span>/);
  assert.ok(output.indexOf('pub-meta') < output.indexOf('class="thumb'), 'Venue badge should stay over the figure');
  assert.match(citation, /venue-acronym/);
  assert.doesNotMatch(citation, /<img\b/);
});
