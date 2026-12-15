/* =====================================================
   SALES AI AGENT - HOMEPAGE ANIMATIONS
===================================================== */

document.addEventListener("DOMContentLoaded", () => {

    /* =====================================
       WORKFLOW CARD ANIMATIONS
    ===================================== */

    const cards = document.querySelectorAll(".reveal-card");

    if (cards.length === 0) return;

    // Browser compatibility
    if (!("IntersectionObserver" in window)) {

        cards.forEach((card) => {
            card.classList.add("is-visible");
        });

        return;
    }

    // Observe cards when they enter the viewport
    const observer = new IntersectionObserver(

        (entries, currentObserver) => {

            entries.forEach((entry) => {

                if (entry.isIntersecting) {

                    entry.target.classList.add("is-visible");

                    currentObserver.unobserve(entry.target);

                }

            });

        },

        {
            threshold: 0.12,
            rootMargin: "0px 0px -25px 0px"
        }

    );

    cards.forEach((card) => {
        observer.observe(card);
    });


    /* =====================================
       LAPTOP MOUSE MOVEMENT EFFECT
    ===================================== */

    const visual = document.querySelector(".hero-visual");
    const laptop = document.querySelector(".laptop");

    if (visual && laptop) {

        visual.addEventListener("mousemove", (event) => {

            const rect = visual.getBoundingClientRect();

            const x = event.clientX - rect.left;
            const y = event.clientY - rect.top;

            const centerX = rect.width / 2;
            const centerY = rect.height / 2;

            const rotateY = ((x - centerX) / centerX) * 5;
            const rotateX = ((centerY - y) / centerY) * 3;

            laptop.style.animation = "none";

            laptop.style.transform =
                `translateY(-5px) rotateY(${-7 + rotateY}deg) rotateX(${2 + rotateX}deg)`;

        });

        visual.addEventListener("mouseleave", () => {

            laptop.style.animation = "";
            laptop.style.transform = "";

        });

    }


    /* =====================================
       CARD HOVER INTERACTION
    ===================================== */

    cards.forEach((card) => {

        card.addEventListener("mouseenter", () => {

            card.style.willChange = "transform";

        });

        card.addEventListener("mouseleave", () => {

            card.style.willChange = "auto";

        });

    });

});