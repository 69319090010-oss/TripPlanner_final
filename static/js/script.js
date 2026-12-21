/* TripPlanner - สคริปต์ฝั่งหน้าเว็บ: เมนู, กล่องฟอร์ม, ตรวจสอบข้อมูล, ค่าตั้งต้นของกราฟ */
const TP = (() => {
  const palette = ['#FF6A13', '#000000', '#FFB27A', '#6B6B6B', '#C2410C', '#D4D4D4'];

  function chartDefaults() {
    if (typeof Chart === 'undefined') return;
    Chart.defaults.font.family = '"IBM Plex Sans Thai", "Noto Sans Thai", Tahoma, sans-serif';
    Chart.defaults.font.size = 13;
    Chart.defaults.color = '#000';
  }
  function moneyTooltip() {
    return { callbacks: { label: c => ` ${c.dataset.label ? c.dataset.label + ': ' : c.label + ': '}฿${Number(c.parsed.y ?? c.parsed).toLocaleString('th-TH', { minimumFractionDigits: 2 })}` } };
  }

  /* ---------- ตรวจสอบข้อมูลก่อนส่งฟอร์ม (ฝั่งหน้าเว็บ) ---------- */
  function validateForm(form) {
    const errors = [];
    form.querySelectorAll('[data-label]').forEach(el => {
      const label = el.dataset.label;
      const value = el.value.trim();
      el.classList.remove('invalid');
      const fail = msg => { errors.push(msg); el.classList.add('invalid'); };

      if (el.hasAttribute('data-required') && !value) { fail(`กรุณากรอก${label}`); return; }
      if (!value) return;

      switch (el.dataset.type) {
        case 'money': {
          const n = value.replace(/,/g, '');
          if (!/^-?\d+(\.\d+)?$/.test(n)) fail(`${label}ต้องเป็นตัวเลขเท่านั้น`);
          else if (Number(n) < 0) fail(`${label}ห้ามติดลบ`);
          else if (el.hasAttribute('data-positive') && Number(n) === 0) fail(`${label}ต้องมากกว่า 0`);
          break;
        }
        case 'url':
          if (!/^https?:\/\//i.test(value)) fail('ลิงก์แผนที่ต้องขึ้นต้นด้วย http:// หรือ https://');
          break;
        case 'lat':
          if (isNaN(Number(value)) || Number(value) < -90 || Number(value) > 90) fail('ละติจูดต้องเป็นตัวเลขระหว่าง -90 ถึง 90');
          break;
        case 'lng':
          if (isNaN(Number(value)) || Number(value) < -180 || Number(value) > 180) fail('ลองจิจูดต้องเป็นตัวเลขระหว่าง -180 ถึง 180');
          break;
      }
      if (el.dataset.min && value < el.dataset.min) fail(`${label}ต้องอยู่ในช่วงวันที่ของทริป`);
      if (el.dataset.max && value > el.dataset.max) fail(`${label}ต้องอยู่ในช่วงวันที่ของทริป`);
    });

    const start = form.querySelector('[data-range-start]');
    const end = form.querySelector('[data-range-end]');
    if (start && end && start.value && end.value && end.value < start.value) {
      end.classList.add('invalid');
      errors.push('วันที่สิ้นสุดต้องไม่ก่อนวันที่เริ่มต้น');
    }
    const lat = form.querySelector('[data-type="lat"]');
    const lng = form.querySelector('[data-type="lng"]');
    if (lat && lng && (lat.value.trim() === '') !== (lng.value.trim() === '')) {
      errors.push('ต้องกรอกทั้งละติจูดและลองจิจูด');
    }
    return errors;
  }

  function showErrors(form, errors) {
    const box = form.querySelector('.form-errors');
    if (!box) return;
    box.innerHTML = '';
    errors.forEach(msg => { const li = document.createElement('li'); li.textContent = msg; box.appendChild(li); });
    box.hidden = errors.length === 0;
    if (errors.length) box.scrollIntoView({ block: 'nearest', behavior: 'smooth' });
  }

  /* ---------- กล่องฟอร์มเพิ่ม / แก้ไข ---------- */
  function localToday() {
    const d = new Date();
    return `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`;
  }
  function openDialog(id, title, data, errors) {
    const dlg = document.getElementById(id);
    if (!dlg) return;
    const form = dlg.querySelector('form');
    form.reset();
    form.querySelectorAll('.invalid').forEach(el => el.classList.remove('invalid'));
    dlg.querySelector('.dlg-title').textContent = title;
    const hasId = data && data.id;
    if (!hasId) {
      form.querySelectorAll('[data-default-today]').forEach(el => { el.value = localToday(); });
    }
    if (data) {
      Object.entries(data).forEach(([key, value]) => {
        const el = form.elements[key];
        if (el && el.type !== 'file') el.value = value === null || value === undefined ? '' : value;
      });
    }
    showErrors(form, errors || []);
    if (!dlg.open) dlg.showModal();
    const first = form.querySelector('input:not([type=hidden]), select, textarea');
    if (first) first.focus();
  }

  function reopen() {
    const r = window.TP_REOPEN;
    if (r) openDialog(r.dialog, r.title, r.data, r.errors);
  }

  document.addEventListener('DOMContentLoaded', () => {
    /* เมนูมือถือ */
    const sidebar = document.getElementById('sidebar');
    const backdrop = document.getElementById('sidebar-backdrop');
    const toggle = document.getElementById('menu-toggle');
    const setMenu = open => {
      if (!sidebar || !toggle) return;
      sidebar.classList.toggle('open', open);
      backdrop.hidden = !open;
      toggle.setAttribute('aria-expanded', String(open));
    };
    if (toggle) toggle.addEventListener('click', () => setMenu(!sidebar.classList.contains('open')));
    if (backdrop) backdrop.addEventListener('click', () => setMenu(false));
    document.addEventListener('keydown', e => { if (e.key === 'Escape') setMenu(false); });

    /* ปิดข้อความแจ้งเตือน */
    document.querySelectorAll('.notice-close').forEach(btn => btn.addEventListener('click', () => btn.closest('.notice').remove()));

    /* เปิด / ปิดกล่องฟอร์ม */
    document.querySelectorAll('[data-open]').forEach(btn => btn.addEventListener('click', () => {
      let data = null;
      if (btn.dataset.row) { try { data = JSON.parse(btn.dataset.row); } catch (e) { data = null; } }
      openDialog(btn.dataset.open, btn.dataset.title || '', data);
    }));
    document.querySelectorAll('[data-close]').forEach(btn => btn.addEventListener('click', () => btn.closest('dialog').close()));
    document.querySelectorAll('dialog').forEach(dlg => dlg.addEventListener('click', e => { if (e.target === dlg) dlg.close(); }));

    /* ตรวจสอบก่อนส่งฟอร์ม */
    document.querySelectorAll('form[data-validate]').forEach(form => form.addEventListener('submit', e => {
      const errors = validateForm(form);
      showErrors(form, errors);
      if (errors.length) e.preventDefault();
    }));

    /* ยืนยันก่อนลบ */
    document.querySelectorAll('form[data-confirm]').forEach(form => form.addEventListener('submit', e => {
      if (!window.confirm(form.dataset.confirm)) e.preventDefault();
    }));

    /* เลือกทริปแล้วโหลดหน้าใหม่ทันที */
    document.querySelectorAll('select[data-autosubmit]').forEach(sel => sel.addEventListener('change', () => sel.form.submit()));

    /* เลือกสถานที่ในกำหนดการ -> เติมชื่อและค่าใช้จ่ายให้ */
    document.querySelectorAll('select[data-place-select]').forEach(sel => sel.addEventListener('change', () => {
      const opt = sel.selectedOptions[0];
      const form = sel.form;
      if (!opt || !opt.value) return;
      if (!form.elements.place_name.value.trim()) form.elements.place_name.value = opt.dataset.name || '';
      if (!form.elements.est_cost.value.trim()) form.elements.est_cost.value = opt.dataset.cost || '';
    }));
  });

  return { palette, chartDefaults, moneyTooltip, reopen, openDialog };
})();
