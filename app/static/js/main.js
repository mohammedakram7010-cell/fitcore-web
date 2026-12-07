document.addEventListener('DOMContentLoaded', () => {
  // Mobile navbar toggle
  const navToggle = document.getElementById('nav-toggle');
  const navMenu = document.getElementById('nav-menu');
  if (navToggle && navMenu) {
    navToggle.addEventListener('click', () => {
      const isOpen = navMenu.classList.toggle('open');
      navToggle.setAttribute('aria-expanded', String(isOpen));
    });
    navMenu.querySelectorAll('a').forEach((link) => {
      link.addEventListener('click', () => {
        navMenu.classList.remove('open');
        navToggle.setAttribute('aria-expanded', 'false');
      });
    });
  }

  // Smooth scroll reveal
  const reveals = document.querySelectorAll('.reveal');
  if ('IntersectionObserver' in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add('in-view');
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.1 }
    );
    reveals.forEach((el) => observer.observe(el));
  } else {
    reveals.forEach((el) => el.classList.add('in-view'));
  }

  // Auto-dismiss flash messages after 5s
  setTimeout(() => {
    const stack = document.getElementById('flash-stack');
    if (stack) stack.remove();
  }, 5500);

  // Free Trial Modal
  const trialModal = document.getElementById('trial-modal');
  const openTrialBtns = [
    document.getElementById('open-trial-modal'),
    document.getElementById('open-trial-modal-2'),
  ].filter(Boolean);
  const closeTrialBtn = document.getElementById('close-trial-modal');

  openTrialBtns.forEach((btn) =>
    btn.addEventListener('click', () => trialModal && trialModal.classList.add('open'))
  );
  if (closeTrialBtn && trialModal) {
    closeTrialBtn.addEventListener('click', () => trialModal.classList.remove('open'));
    trialModal.addEventListener('click', (e) => {
      if (e.target === trialModal) trialModal.classList.remove('open');
    });
  }

  // Facility Gallery Filter + Lightbox
  const galleryTabs = document.querySelectorAll('#gallery-tabs .tab-btn');
  const galleryCards = document.querySelectorAll('#gallery-grid .gallery-card');
  galleryTabs.forEach((tab) => {
    tab.addEventListener('click', () => {
      galleryTabs.forEach((t) => t.classList.remove('active'));
      tab.classList.add('active');
      const cat = tab.dataset.cat;
      galleryCards.forEach((card) => {
        card.style.display = cat === 'all' || card.dataset.cat === cat ? '' : 'none';
      });
    });
  });

  const lightbox = document.getElementById('lightbox-modal');
  const lbImg = document.getElementById('lightbox-img');
  const lbTitle = document.getElementById('lightbox-title');
  const lbCaption = document.getElementById('lightbox-caption');
  const closeLb = document.getElementById('close-lightbox');

  galleryCards.forEach((card) => {
    card.addEventListener('click', () => {
      if (!lightbox) return;
      lbImg.src = card.dataset.src;
      lbImg.alt = card.dataset.title;
      lbTitle.textContent = card.dataset.title;
      lbCaption.textContent = card.dataset.caption || '';
      lightbox.classList.add('open');
    });
  });
  if (closeLb && lightbox) {
    closeLb.addEventListener('click', () => lightbox.classList.remove('open'));
    lightbox.addEventListener('click', (e) => {
      if (e.target === lightbox) lightbox.classList.remove('open');
    });
  }

  // Testimonial Slider
  const slides = document.querySelectorAll('#review-slider .review-slide');
  const prevBtn = document.getElementById('slider-prev');
  const nextBtn = document.getElementById('slider-next');
  let slideIdx = 0;
  const showSlide = (idx) => {
    if (!slides.length) return;
    slideIdx = (idx + slides.length) % slides.length;
    slides.forEach((s, i) => {
      s.style.display = i === slideIdx ? 'block' : 'none';
    });
  };
  if (prevBtn) prevBtn.addEventListener('click', () => showSlide(slideIdx - 1));
  if (nextBtn) nextBtn.addEventListener('click', () => showSlide(slideIdx + 1));

  // Timetable Live Filter
  const catSel = document.getElementById('filter-category');
  const daySel = document.getElementById('filter-day');
  const trainerSel = document.getElementById('filter-trainer');
  const slotSel = document.getElementById('filter-slot');
  const tbody = document.getElementById('timetable-body');

  const escapeHtml = (str) =>
    String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');

  const loadTimetable = async () => {
    if (!tbody) return;
    const params = new URLSearchParams();
    if (catSel.value) params.set('category', catSel.value);
    if (daySel.value) params.set('day', daySel.value);
    if (trainerSel.value) params.set('trainer_id', trainerSel.value);
    if (slotSel.value) params.set('time_slot', slotSel.value);

    const res = await fetch('/api/timetable?' + params.toString());
    if (!res.ok) return;
    const data = await res.json();
    const sessions = data.sessions || [];

    if (!sessions.length) {
      tbody.innerHTML = '<tr><td colspan="6" style="text-align:center;color:var(--text-muted);">No matching sessions found.</td></tr>';
      return;
    }

    tbody.innerHTML = sessions
      .map((s) => {
        const availBadge =
          s.spots_remaining > 0
            ? `<span class="badge badge-lime">${s.spots_remaining} / ${s.capacity} spots left</span>`
            : `<span class="badge badge-warn">Full &middot; ${s.waitlist_count} waitlisted</span>`;

        const actionHtml = window.FITCORE_IS_AUTHENTICATED
          ? `<form method="POST" action="/portal/book/${s.id}">
               <input type="hidden" name="csrf_token" value="${escapeHtml(window.FITCORE_CSRF_TOKEN)}" />
               <button type="submit" class="btn ${s.spots_remaining > 0 ? 'btn-lime' : 'btn-outline'} btn-sm">
                 ${s.spots_remaining > 0 ? 'Reserve Spot' : 'Join Waitlist'}
               </button>
             </form>`
          : `<a href="${escapeHtml(window.FITCORE_LOGIN_URL)}" class="btn btn-outline btn-sm">Login to Book</a>`;

        return `
          <tr>
            <td><strong>${escapeHtml(s.class_name)}</strong><br><small style="color:var(--text-dim);">${escapeHtml(s.room)} &middot; ${s.duration_minutes} min</small></td>
            <td><span class="badge badge-lime">${escapeHtml(s.category)}</span></td>
            <td>${escapeHtml(s.day_name)} (${escapeHtml(s.date_label)})<br><small style="color:var(--text-muted);">${escapeHtml(s.time_label)}</small></td>
            <td>${escapeHtml(s.trainer_name)}</td>
            <td>${availBadge}</td>
            <td>${actionHtml}</td>
          </tr>
        `;
      })
      .join('');
  };

  [catSel, daySel, trainerSel, slotSel].forEach((sel) => {
    if (sel) sel.addEventListener('change', loadTimetable);
  });
});
