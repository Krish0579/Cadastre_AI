import streamlit as st
import streamlit.components.v1 as components

def inject_advanced_ux():
    # 1. Interactive Animated Background (Light Theme - React Bits style 'Mesh/Waves')
    # This sits fixed behind the Streamlit app
    components.html(
        """
        <style>
            #canvas-container {
                position: fixed;
                top: 0;
                left: 0;
                width: 100vw;
                height: 100vh;
                z-index: -1;
                pointer-events: none;
                background: linear-gradient(120deg, #f8fafc 0%, #e2e8f0 100%);
            }
        </style>
        <div id="canvas-container">
            <canvas id="mesh-canvas"></canvas>
        </div>
        <script>
            // Simple interactive particle mesh background
            const canvas = document.getElementById('mesh-canvas');
            const ctx = canvas.getContext('2d');
            canvas.width = window.innerWidth;
            canvas.height = window.innerHeight;
            
            let particles = [];
            const colors = ['rgba(59, 130, 246, 0.15)', 'rgba(16, 185, 129, 0.15)', 'rgba(99, 102, 241, 0.15)'];
            
            for(let i = 0; i < 50; i++) {
                particles.push({
                    x: Math.random() * canvas.width,
                    y: Math.random() * canvas.height,
                    vx: (Math.random() - 0.5) * 0.5,
                    vy: (Math.random() - 0.5) * 0.5,
                    radius: Math.random() * 3 + 1,
                    color: colors[Math.floor(Math.random() * colors.length)]
                });
            }
            
            function animate() {
                ctx.clearRect(0, 0, canvas.width, canvas.height);
                for(let p of particles) {
                    p.x += p.vx;
                    p.y += p.vy;
                    if(p.x < 0 || p.x > canvas.width) p.vx *= -1;
                    if(p.y < 0 || p.y > canvas.height) p.vy *= -1;
                    
                    ctx.beginPath();
                    ctx.arc(p.x, p.y, p.radius, 0, Math.PI * 2);
                    ctx.fillStyle = p.color;
                    ctx.fill();
                }
                
                // Draw connecting lines
                for(let i=0; i<particles.length; i++) {
                    for(let j=i+1; j<particles.length; j++) {
                        let dx = particles[i].x - particles[j].x;
                        let dy = particles[i].y - particles[j].y;
                        let dist = Math.sqrt(dx*dx + dy*dy);
                        if(dist < 150) {
                            ctx.beginPath();
                            ctx.moveTo(particles[i].x, particles[i].y);
                            ctx.lineTo(particles[j].x, particles[j].y);
                            ctx.strokeStyle = `rgba(99, 102, 241, ${0.1 - dist/1500})`;
                            ctx.lineWidth = 1;
                            ctx.stroke();
                        }
                    }
                }
                requestAnimationFrame(animate);
            }
            animate();
            
            // GSAP Integration to animate Streamlit's parent DOM from inside the iframe!
            // Note: Since this is an iframe, we need to access window.parent.document
            const parentDoc = window.parent.document;
            
            // Inject GSAP into parent
            if (!parentDoc.getElementById('gsap-script')) {
                const script = parentDoc.createElement('script');
                script.id = 'gsap-script';
                script.src = 'https://cdnjs.cloudflare.com/ajax/libs/gsap/3.12.2/gsap.min.js';
                script.onload = () => {
                    const gsap = window.parent.gsap;
                    
                    // Add smooth interactive hover effects to buttons
                    const buttons = parentDoc.querySelectorAll('.stButton > button');
                    buttons.forEach(btn => {
                        btn.addEventListener('mouseenter', () => {
                            gsap.to(btn, { scale: 1.05, duration: 0.2, ease: "power1.out" });
                        });
                        btn.addEventListener('mouseleave', () => {
                            gsap.to(btn, { scale: 1, duration: 0.2, ease: "power1.out" });
                        });
                    });
                    
                    // Stagger animate metric cards
                    const metrics = parentDoc.querySelectorAll('[data-testid="stMetric"]');
                    gsap.fromTo(metrics, 
                        { y: 30, opacity: 0 }, 
                        { y: 0, opacity: 1, duration: 0.8, stagger: 0.1, ease: "back.out(1.7)" }
                    );
                };
                parentDoc.head.appendChild(script);
            }
        </script>
        """,
        height=0,
    )
