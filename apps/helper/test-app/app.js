// Tiny single-page app: the address changes with history.pushState and the page is NOT reloaded.
const TITLES = { '/dashboard': 'Dashboard', '/sales': 'Sales', '/reports': 'Reports' };
const invoices = [
  ['INV-001', 'Asha Traders', '12,500'],
  ['INV-002', 'Kiran Stores', '8,200'],
  ['INV-003', 'Meera & Co', '31,000'],
];

function renderRows() {
  document.getElementById('rows').innerHTML = invoices
    .map(([no, who, amt]) => `<tr><td>${no}</td><td>${who}</td><td>${amt}</td><td><button type="button" class="view">View</button></td></tr>`)
    .join('');
}

function show(path) {
  const name = TITLES[path] ?? 'Dashboard';
  document.getElementById('view-title').textContent = name;
  document.title = `Test Books: ${name}`;
  document.getElementById('view-invoices').hidden = name !== 'Sales';
  for (const link of document.querySelectorAll('nav a')) {
    link.toggleAttribute('aria-current', link.getAttribute('href') === path);
    if (link.getAttribute('href') === path) link.setAttribute('aria-current', 'page');
  }
}

document.addEventListener('click', (event) => {
  const link = event.target.closest('a[data-nav]');
  if (link) {
    event.preventDefault();
    history.pushState({}, '', link.getAttribute('href'));
    show(location.pathname);
  }
});
window.addEventListener('popstate', () => show(location.pathname));

// Dropdown menu
const actions = document.getElementById('actions');
const menu = document.getElementById('actions-menu');
actions.addEventListener('click', () => {
  const open = menu.hidden;
  menu.hidden = !open;
  actions.setAttribute('aria-expanded', String(open));
});

// A component with an OPEN shadow root (the Helper must see inside it).
class DemoWidget extends HTMLElement {
  connectedCallback() {
    const root = this.attachShadow({ mode: 'open' });
    root.innerHTML = '<button type="button">Shadow action</button>';
  }
}
customElements.define('showpath-demo-widget', DemoWidget);

renderRows();
show(location.pathname === '/' ? '/sales' : location.pathname);
if (location.pathname === '/') history.replaceState({}, '', '/sales');
