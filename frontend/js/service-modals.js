// Opens the matching detail modal when a card is clicked (Services page and homepage).
(() => {
    'use strict';
    const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)');
    const CLOSE_MS = 200; // matches service-modal-out in service-modals.css

    function openModal(modal) {
        if (modal.open) return;
        // Keep the page from shifting sideways when its scrollbar disappears.
        const scrollbar = window.innerWidth - document.documentElement.clientWidth;
        document.body.style.paddingRight = scrollbar ? `${scrollbar}px` : '';
        document.documentElement.style.overflow = 'hidden';
        modal.showModal();
        modal.querySelector('.sm-body').scrollTop = 0;
    }

    function resetPage(modal) {
        modal.classList.remove('is-closing');
        document.documentElement.style.overflow = '';
        document.body.style.paddingRight = '';
    }

    function closeModal(modal, afterClose) {
        if (!modal.open || modal.classList.contains('is-closing')) return;
        modal.classList.add('is-closing');
        setTimeout(() => {
            modal.close(); // also returns focus to the card's button
            resetPage(modal);
            if (afterClose) afterClose();
        }, reducedMotion.matches ? 0 : CLOSE_MS);
    }

    function openChat() {
        const toggle = document.getElementById('chat-toggle');
        if (toggle && toggle.getAttribute('aria-expanded') !== 'true') toggle.click();
        document.getElementById('chat-input')?.focus();
    }

    document.querySelectorAll('[data-service-modal]').forEach((card) => {
        const modal = document.getElementById(card.dataset.serviceModal);
        if (!modal) return;

        // The arrow button inside the card gives keyboard users the same action.
        card.addEventListener('click', () => openModal(modal));

        // Only close when the press also started outside, so selecting text
        // and releasing the mouse outside the panel doesn't close it.
        let pressedOutside = false;
        modal.addEventListener('pointerdown', (event) => { pressedOutside = event.target === modal; });
        modal.addEventListener('click', (event) => {
            if (event.target === modal && pressedOutside) closeModal(modal);
            else if (event.target.closest('[data-close-modal]')) closeModal(modal);
            else if (event.target.closest('[data-open-chat]')) closeModal(modal, openChat);
        });
        modal.addEventListener('cancel', (event) => { // Escape key
            event.preventDefault();
            closeModal(modal);
        });
        // Browsers can close a dialog themselves, e.g. on a repeated Escape.
        modal.addEventListener('close', () => { if (!modal.open) resetPage(modal); });
    });
})();
