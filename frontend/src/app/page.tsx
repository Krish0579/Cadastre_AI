"use client";

import { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import gsap from "gsap";
import { MapPin, Shield, BrainCircuit, ArrowRight } from "lucide-react";

export default function Home() {
  const router = useRouter();
  const heroRef = useRef<HTMLDivElement>(null);
  const formRef = useRef<HTMLDivElement>(null);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    const tl = gsap.timeline();
    
    tl.fromTo(
      heroRef.current,
      { opacity: 0, y: 40 },
      { opacity: 1, y: 0, duration: 1, ease: "power3.out" }
    ).fromTo(
      formRef.current,
      { opacity: 0, x: 40 },
      { opacity: 1, x: 0, duration: 0.8, ease: "power3.out" },
      "-=0.6"
    );
  }, []);

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError("");

    try {
      const res = await fetch("http://localhost:8000/api/auth/login", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ username, password }),
      });

      if (res.ok) {
        const data = await res.json();
        localStorage.setItem("token", data.token);
        localStorage.setItem("username", data.username);
        
        // GSAP transition out
        gsap.to([heroRef.current, formRef.current], {
          opacity: 0,
          y: -30,
          duration: 0.4,
          stagger: 0.1,
          onComplete: () => router.push("/dashboard")
        });
      } else {
        setError("Invalid credentials. Use admin / Admin@123");
        gsap.fromTo(formRef.current, { x: -10 }, { x: 10, duration: 0.1, yoyo: true, repeat: 3 });
      }
    } catch (err) {
      setError("Server error. Please ensure FastAPI is running on port 8000.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <main className="min-h-screen bg-slate-50 text-slate-900 flex items-center justify-center p-6 font-[family-name:var(--font-geist-sans)]">
      
      {/* Background Decorative Blobs */}
      <div className="absolute top-0 left-0 w-full h-full overflow-hidden pointer-events-none z-0">
        <div className="absolute top-[-10%] left-[-10%] w-[50%] h-[50%] bg-indigo-500/10 rounded-full blur-[120px]"></div>
        <div className="absolute bottom-[-10%] right-[-10%] w-[50%] h-[50%] bg-emerald-500/10 rounded-full blur-[120px]"></div>
      </div>

      <div className="max-w-6xl w-full grid md:grid-cols-2 gap-16 items-center z-10 relative">
        
        {/* Left: Branding */}
        <div ref={heroRef} className="space-y-8 pl-4">
          <div className="inline-flex items-center space-x-2 bg-indigo-100 text-indigo-700 px-4 py-2 rounded-full text-sm font-semibold shadow-sm border border-indigo-200">
            <span className="relative flex h-2.5 w-2.5">
              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-indigo-400 opacity-75"></span>
              <span className="relative inline-flex rounded-full h-2.5 w-2.5 bg-indigo-500"></span>
            </span>
            <span>Enterprise Edition v2.0</span>
          </div>
          
          <h1 className="text-6xl font-extrabold tracking-tight text-slate-900 leading-[1.1]">
            Next-Generation<br/>
            <span className="text-transparent bg-clip-text bg-gradient-to-r from-indigo-600 to-cyan-500">
              Land Registration
            </span>
          </h1>
          
          <p className="text-xl text-slate-500 max-w-lg font-medium">
            AI-powered spatial verification, cryptographic title ledgers, and automated encroachment detection.
          </p>

          <div className="grid grid-cols-2 gap-8 pt-6">
            <div className="flex items-start space-x-4">
              <div className="bg-emerald-100 p-2.5 rounded-xl text-emerald-600 shadow-sm border border-emerald-200 mt-1">
                <MapPin className="w-5 h-5" />
              </div>
              <div>
                <h3 className="font-bold text-slate-800">Topology Engine</h3>
                <p className="text-sm text-slate-500 font-medium">Sub-meter precision snapping</p>
              </div>
            </div>
            <div className="flex items-start space-x-4">
              <div className="bg-purple-100 p-2.5 rounded-xl text-purple-600 shadow-sm border border-purple-200 mt-1">
                <Shield className="w-5 h-5" />
              </div>
              <div>
                <h3 className="font-bold text-slate-800">SHA-256 Ledgers</h3>
                <p className="text-sm text-slate-500 font-medium">Cryptographically secure</p>
              </div>
            </div>
          </div>
        </div>

        {/* Right: Login Form */}
        <div className="flex justify-end pr-4">
          <div ref={formRef} className="bg-white/80 backdrop-blur-xl border border-slate-200/60 p-10 rounded-[2rem] shadow-2xl relative w-full max-w-md">
            
            <div className="mb-8">
              <h2 className="text-2xl font-bold text-slate-900">Authenticate</h2>
              <p className="text-slate-500 text-sm mt-1 font-medium">Sign in to access the command center.</p>
            </div>
            
            {error && (
              <div className="bg-red-50 border border-red-200 text-red-600 px-4 py-3 rounded-xl mb-6 text-sm font-medium shadow-sm">
                {error}
              </div>
            )}

            <form onSubmit={handleLogin} className="space-y-5">
              <div>
                <label className="block text-sm font-semibold text-slate-700 mb-2">Username</label>
                <input 
                  type="text" 
                  value={username}
                  onChange={(e) => setUsername(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-4 py-3.5 text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all font-medium"
                  placeholder="admin"
                  required
                />
              </div>
              <div>
                <label className="block text-sm font-semibold text-slate-700 mb-2">Password</label>
                <input 
                  type="password" 
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  className="w-full bg-slate-50 border border-slate-200 rounded-xl px-4 py-3.5 text-slate-900 focus:outline-none focus:ring-2 focus:ring-indigo-500/20 focus:border-indigo-500 transition-all font-medium"
                  placeholder="••••••••"
                  required
                />
              </div>
              
              <button 
                type="submit" 
                disabled={loading}
                className="w-full bg-slate-900 hover:bg-indigo-600 text-white font-semibold py-4 rounded-xl transition-all shadow-md hover:shadow-lg hover:-translate-y-0.5 flex justify-center items-center group mt-4"
              >
                {loading ? "Verifying..." : "Access System"}
                {!loading && <ArrowRight className="w-5 h-5 ml-2 group-hover:translate-x-1 transition-transform" />}
              </button>
            </form>

            <div className="mt-8 text-center text-xs font-semibold text-slate-400 uppercase tracking-widest">
              Authorized personnel only
            </div>
          </div>
        </div>

      </div>
    </main>
  );
}
