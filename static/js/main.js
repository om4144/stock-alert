/* ══════════════════════════════════════════════
   StockPulse · main.js
   ══════════════════════════════════════════════ */

// ── Live clock ────────────────────────────────────────────────────────────────
function updateClock() {
  const el = document.getElementById('live-clock');
  if (!el) return;
  const now = new Date();
  el.textContent = now.toLocaleTimeString('en-IN', {
    hour: '2-digit', minute: '2-digit', second: '2-digit', hour12: false,
  }) + '  IST';
}
setInterval(updateClock, 1000);
updateClock();


// ── Helpers ───────────────────────────────────────────────────────────────────
const $      = id => document.getElementById(id);
const show   = id => $(id)?.classList.remove('hidden');
const hide   = id => $(id)?.classList.add('hidden');
const setText = (id, val) => { if ($(id)) $(id).textContent = val; };

function formatCurrency(num) {
  return '₹ ' + Number(num).toLocaleString('en-IN', {
    minimumFractionDigits: 2, maximumFractionDigits: 2,
  });
}
function formatDate(str) {
  const d = new Date(str + 'T00:00:00');
  return d.toLocaleDateString('en-IN', { day: 'numeric', month: 'short', year: 'numeric' });
}
function formatNewsDate(iso) {
  const d = new Date(iso);
  return d.toLocaleDateString('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric',
    hour: '2-digit', minute: '2-digit',
  });
}
function escHtml(str) {
  return (str || '')
    .replace(/&/g, '&amp;').replace(/</g, '&lt;')
    .replace(/>/g, '&gt;').replace(/"/g, '&quot;');
}


// ── Collect & validate form inputs ────────────────────────────────────────────
function getFormValues() {
  const v = {
    stock_name:  $('stock_name')?.value.trim(),
    email:       $('email')?.value.trim(),
    lower_limit: parseFloat($('lower_limit')?.value),
    upper_limit: parseFloat($('upper_limit')?.value),
  };

  if (!v.stock_name)                            return { error: 'Stock name is required.' };
  if (!v.email || !v.email.includes('@'))       return { error: 'A valid email address is required.' };
  if (isNaN(v.lower_limit) || v.lower_limit < 0) return { error: 'Lower limit must be a positive number.' };
  if (isNaN(v.upper_limit) || v.upper_limit < 0) return { error: 'Upper limit must be a positive number.' };
  if (v.lower_limit >= v.upper_limit)           return { error: 'Lower limit must be less than upper limit.' };

  return v;
}


// ── Main fetch ────────────────────────────────────────────────────────────────
async function fetchData() {
  const btn     = $('fetch-btn');
  const label   = btn.querySelector('.btn-label');
  const spinner = $('spinner');

  const values = getFormValues();
  if (values.error) { showError(values.error); return; }

  // Loading state
  btn.disabled = true;
  label.classList.add('hidden');
  spinner.classList.remove('hidden');
  hide('error-box');

  try {
    const res  = await fetch('/api/data', {
      method:  'POST',
      headers: { 'Content-Type': 'application/json' },
      body:    JSON.stringify(values),
    });
    const data = await res.json();
    if (data.status === 'error') throw new Error(data.message);
    renderResults(data);
  } catch (err) {
    showError(err.message || 'Something went wrong. Please try again.');
  } finally {
    btn.disabled = false;
    label.classList.remove('hidden');
    spinner.classList.add('hidden');
  }
}

function showError(msg) {
  const box = $('error-box');
  box.textContent = '⚠ ' + msg;
  show('error-box');
}


// ── Render results ─────────────────────────────────────────────────────────────
function renderResults(data) {
  // Hero
  $('hero-title').textContent = data.company;
  $('hero-sub').textContent   = data.stock;

  // Results header
  setText('res-company', data.company);
  setText('res-ticker',  data.stock + (data.ticker ? `  ·  ${data.ticker}` : ''));

  // Price cards
  setText('today-close',     formatCurrency(data.today_close));
  setText('today-date',      formatDate(data.today));
  setText('yesterday-close', formatCurrency(data.yesterday_close));
  setText('yesterday-date',  formatDate(data.yesterday));

  const sign = data.change_pct > 0 ? '+' : '';
  setText('change-pct', `${data.symbol} ${sign}${data.change_pct}%`);
  setText('change-dir', data.direction === 'up'
    ? 'Increase from previous close'
    : 'Decrease from previous close');

  const changeCard = $('card-change');
  changeCard.classList.remove('change-up', 'change-down');
  changeCard.classList.add(data.direction === 'up' ? 'change-up' : 'change-down');
  changeCard.querySelector('.card-value').style.color =
    data.direction === 'up' ? 'var(--green)' : 'var(--red)';

  // Threshold bar
  renderThresholdBar(data.change_pct, data.lower_limit, data.upper_limit);

  // Alert badge
  hide('alert-badge');
  if (data.alert_sent) {
    $('alert-text').textContent =
      `📧 Email alert sent — stock ${data.alert_reason}.`;
    show('alert-badge');
  }

  // News
  renderNews(data.articles);

  // Switch views
  hide('form-section');
  show('results-section');
}


// ── Threshold bar ──────────────────────────────────────────────────────────────
function renderThresholdBar(change, lower, upper) {
  setText('tbar-lower', `−${lower}%`);
  setText('tbar-upper', `+${upper}%`);

  const span = Math.max(lower, upper) * 2.5;
  const pct  = Math.min(Math.max(((change + span) / (span * 2)) * 100, 2), 98);
  $('tbar-needle').style.left = pct + '%';
}


// ── Render news ────────────────────────────────────────────────────────────────
function renderNews(articles) {
  const list = $('news-list');
  list.innerHTML = '';

  if (!articles || articles.length === 0) {
    list.innerHTML = '<p style="color:var(--muted);font-size:.82rem;">No recent articles found.</p>';
    show('news-section');
    return;
  }

  articles.forEach(art => {
    const item = document.createElement('div');
    item.className = 'news-item';
    const titleHTML = art.url
      ? `<a href="${escHtml(art.url)}" target="_blank" rel="noopener">${escHtml(art.title)}</a>`
      : escHtml(art.title);
    item.innerHTML = `
      <div class="news-source">${escHtml(art.source)}</div>
      <div class="news-title">${titleHTML}</div>
      ${art.description ? `<div class="news-desc">${escHtml(art.description)}</div>` : ''}
      ${art.publishedAt ? `<div class="news-date">${formatNewsDate(art.publishedAt)}</div>` : ''}
    `;
    list.appendChild(item);
  });
  show('news-section');
}


// ── Reset to form ──────────────────────────────────────────────────────────────
function resetForm() {
  hide('results-section');
  hide('news-section');
  hide('alert-badge');
  hide('error-box');
  $('hero-title').textContent = 'Track Any Stock';
  $('hero-sub').textContent   = 'Enter your stock details below to begin';
  show('form-section');
}