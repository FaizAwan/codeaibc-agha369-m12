/* Small helpers. Every page also works without this file. */
(function () {
  'use strict';
  var $ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };

  // Phone menu
  $('[data-menu]').forEach(function (b) {
    function set(open) { document.body.classList.toggle('menu-open', open); b.setAttribute('aria-expanded', open); }
    b.addEventListener('click', function () { set(!document.body.classList.contains('menu-open')); });
    document.addEventListener('keydown', function (e) { if (e.key === 'Escape') { set(false); } });
  });

  // Filters apply as soon as they change
  $('[data-auto]').forEach(function (el) { el.addEventListener('change', function () { if (el.value || el.tagName === 'SELECT') { el.form.submit(); } }); });

  // One save per click, and go to the first field that needs fixing
  $('form[method="post"]').forEach(function (f) {
    f.addEventListener('submit', function (e) {
      if (f.dataset.sent) { e.preventDefault(); return; }
      f.dataset.sent = '1';
      $('button[type="submit"]', f).forEach(function (b) { b.setAttribute('aria-busy', 'true'); });
    });
  });
  window.addEventListener('pageshow', function () { $('form[data-sent]').forEach(function (f) { delete f.dataset.sent; $('[aria-busy]', f).forEach(function (b) { b.removeAttribute('aria-busy'); }); }); });
  var bad = document.querySelector('[aria-invalid="true"]'); if (bad) { bad.focus(); }

  // Long case / product lists get a search box
  $('[data-entry] select').forEach(function (sel) {
    if (sel.options.length < 12) { return; }
    var all = Array.prototype.slice.call(sel.options), box = document.createElement('input');
    box.type = 'search'; box.className = 'pick'; box.placeholder = 'Naam likh kar dhoondein';
    box.setAttribute('aria-label', 'List mein dhoondein');
    sel.parentNode.insertBefore(box, sel);
    box.addEventListener('input', function () {
      var q = box.value.trim().toLowerCase(), now = sel.value;
      var hits = all.filter(function (o) { return !o.value || o.value === now || o.text.toLowerCase().indexOf(q) > -1; });
      sel.replaceChildren.apply(sel, hits); sel.value = now;
      var found = hits.filter(function (o) { return o.value && o.text.toLowerCase().indexOf(q) > -1; });
      if (q && found.length === 1) { sel.value = found[0].value; }
    });
    box.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); sel.focus(); } });
  });

  // Live hisaab under the sale and purchase forms (the server works it out again on save)
  $('[data-calc]').forEach(function (out) {
    var f = out.closest('form');
    function n(name) { return parseFloat((f.elements[name] || {}).value) || 0; }
    function rs(v) { return (v < 0 ? '-' : '') + 'Rs ' + Math.round(Math.abs(v)).toLocaleString('en-US'); }
    function draw() {
      var rows;
      if (out.dataset.calc === 'sale') {
        var price = n('total_price'), count = n('instalments_total');
        rows = [['Profit', rs(price - n('cost_price'))]];
        if (f.elements.sale_type.value !== 'cash') {
          rows.push(['Advance ke baad baqi', rs(price - n('down_payment'))]);
          if (n('instalment_amount') || count) { rows.push(['Har instalment', rs(n('instalment_amount') || (price - n('down_payment')) / count)]); }
        }
        out.hidden = !price && !n('cost_price');
      } else {
        var cost = n('dealer_price') * n('quantity') + n('transport_labor');
        rows = [['Total item cost', rs(cost)], ['Cost/item', rs(n('quantity') ? cost / n('quantity') : 0)], ['Dealer payable', rs(cost - n('paid_amount'))]];
        out.hidden = !cost;
      }
      out.replaceChildren.apply(out, rows.map(function (r) {
        var d = document.createElement('div'), t = document.createElement('dt'), v = document.createElement('dd');
        t.textContent = r[0]; v.textContent = r[1]; d.append(t, v); return d;
      }));
    }
    f.addEventListener('input', draw); f.addEventListener('change', draw); draw();
  });

  // Copy the report (the sandbox may block the clipboard API, so select + copy is the fallback)
  $('[data-copy]').forEach(function (b) {
    var label = b.textContent;
    b.addEventListener('click', function () {
      var t = document.getElementById(b.dataset.copy);
      function say(ok) { b.textContent = ok ? 'Copy ho gaya' : 'Text select hai, copy karein'; setTimeout(function () { b.textContent = label; }, 2500); }
      function old() { t.focus(); t.select(); var ok = false; try { ok = document.execCommand('copy'); } catch (e) { ok = false; } say(ok); }
      if (navigator.clipboard && navigator.clipboard.writeText) { navigator.clipboard.writeText(t.value).then(function () { say(true); }, old); } else { old(); }
    });
  });
})();
