"use client";

import { useEffect, useState, useRef } from "react";
import { useRouter } from "next/navigation";
import Map, { Source, Layer, NavigationControl } from "react-map-gl/maplibre";
import "maplibre-gl/dist/maplibre-gl.css";
import gsap from "gsap";
import { LogOut, Layers, Map as MapIcon, ShieldCheck, Activity, Search, Bell, Settings } from "lucide-react";

const MAP_STYLE = {
  version: 8,
  sources: {
    osm: {
      type: "raster",
      tiles: ["https://a.tile.openstreetmap.org/{z}/{x}/{y}.png"],
      tileSize: 256,
      attribution: "&copy; OpenStreetMap Contributors",
    },
  },
  layers: [
    {
      id: "osm",
      type: "raster",
      source: "osm",
      minzoom: 0,
      maxzoom: 22,
    },
  ],
};

export default function Dashboard() {
  const router = useRouter();
  const [parcels, setParcels] = useState<any>(null);
  const sidebarRef = useRef<HTMLDivElement>(null);
  const headerRef = useRef<HTMLDivElement>(null);
  const contentRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    // Check Auth
    const token = localStorage.getItem("token");
    if (!token) {
      router.push("/");
      return;
    }

    // Fetch Parcels GeoJSON from FastAPI
    fetch("http://localhost:8000/api/parcels")
      .then(res => res.json())
      .then(data => setParcels(data))
      .catch(err => console.error("Failed to load parcels", err));

    // Staggered Entry Animations
    gsap.fromTo(sidebarRef.current, { x: -50, opacity: 0 }, { x: 0, opacity: 1, duration: 0.5, ease: "power2.out" });
    gsap.fromTo(headerRef.current, { y: -20, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, delay: 0.2, ease: "power2.out" });
    gsap.fromTo(contentRef.current, { y: 20, opacity: 0 }, { y: 0, opacity: 1, duration: 0.5, delay: 0.4, ease: "power2.out" });

  }, [router]);

  const handleLogout = () => {
    localStorage.removeItem("token");
    router.push("/");
  };

  return (
    <div className="flex h-screen bg-slate-50 text-slate-900 font-[family-name:var(--font-geist-sans)]">
      
      {/* Sidebar */}
      <div ref={sidebarRef} className="w-64 bg-white border-r border-slate-200 flex flex-col z-20 shadow-sm">
        <div className="p-6 border-b border-slate-100 flex items-center space-x-3">
          <div className="bg-indigo-600 p-2 rounded-lg text-white">
            <Layers className="w-6 h-6" />
          </div>
          <div>
            <h2 className="text-lg font-bold text-slate-900 leading-tight">CadastreAI</h2>
            <p className="text-xs text-slate-500 font-medium">Enterprise Console</p>
          </div>
        </div>
        
        <div className="p-4">
          <p className="text-xs font-semibold text-slate-400 uppercase tracking-wider mb-4 ml-2">Main Menu</p>
          <nav className="space-y-1">
            <button className="w-full flex items-center space-x-3 px-4 py-2.5 bg-indigo-50 text-indigo-700 rounded-lg transition-colors font-medium">
              <MapIcon className="w-5 h-5" />
              <span>Map Studio</span>
            </button>
            <button className="w-full flex items-center space-x-3 px-4 py-2.5 hover:bg-slate-50 text-slate-600 rounded-lg transition-colors font-medium">
              <Layers className="w-5 h-5" />
              <span>Topology QA</span>
            </button>
            <button className="w-full flex items-center space-x-3 px-4 py-2.5 hover:bg-slate-50 text-slate-600 rounded-lg transition-colors font-medium">
              <ShieldCheck className="w-5 h-5" />
              <span>Title Ledgers</span>
            </button>
            <button className="w-full flex items-center space-x-3 px-4 py-2.5 hover:bg-slate-50 text-slate-600 rounded-lg transition-colors font-medium">
              <Activity className="w-5 h-5" />
              <span>AI Copilot</span>
            </button>
          </nav>
        </div>

        <div className="mt-auto p-4 border-t border-slate-100">
          <button 
            onClick={handleLogout}
            className="w-full flex items-center space-x-3 px-4 py-2.5 hover:bg-red-50 hover:text-red-600 text-slate-500 rounded-lg transition-colors font-medium"
          >
            <LogOut className="w-5 h-5" />
            <span>Sign Out</span>
          </button>
        </div>
      </div>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0 overflow-hidden">
        
        {/* Header */}
        <header ref={headerRef} className="h-16 bg-white border-b border-slate-200 flex items-center justify-between px-8 z-10 shadow-sm">
          <div className="flex items-center space-x-4">
            <h1 className="text-xl font-semibold text-slate-800">Command Center</h1>
            <span className="bg-emerald-100 text-emerald-700 text-xs px-2.5 py-1 rounded-full font-medium border border-emerald-200">System Online</span>
          </div>
          
          <div className="flex items-center space-x-6">
            <div className="relative">
              <Search className="w-4 h-4 absolute left-3 top-1/2 -translate-y-1/2 text-slate-400" />
              <input 
                type="text" 
                placeholder="Search parcels..."
                className="pl-9 pr-4 py-2 bg-slate-100 border-none rounded-lg text-sm focus:outline-none focus:ring-2 focus:ring-indigo-500 w-64 transition-all"
              />
            </div>
            <button className="text-slate-400 hover:text-slate-600 transition-colors relative">
              <Bell className="w-5 h-5" />
              <span className="absolute -top-1 -right-1 w-2 h-2 bg-red-500 rounded-full"></span>
            </button>
            <div className="w-8 h-8 rounded-full bg-indigo-100 border border-indigo-200 flex items-center justify-center text-indigo-700 font-bold text-sm">
              AD
            </div>
          </div>
        </header>

        {/* Dashboard Grid Content */}
        <main ref={contentRef} className="flex-1 p-8 overflow-y-auto bg-slate-50/50">
          
          {/* Stats Row */}
          <div className="grid grid-cols-4 gap-6 mb-8">
            <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200/60 hover:shadow-md transition-shadow">
              <h3 className="text-sm font-semibold text-slate-500 mb-1">SURVEYED EXTENT</h3>
              <div className="flex items-baseline space-x-2">
                <span className="text-3xl font-bold text-slate-800">2,137.0</span>
                <span className="text-sm text-slate-500 font-medium">Cents</span>
              </div>
              <p className="text-xs text-slate-400 mt-2">8.65 ha • 20 legal parcels</p>
            </div>
            
            <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200/60 hover:shadow-md transition-shadow">
              <h3 className="text-sm font-semibold text-slate-500 mb-1">STRUCTURES BUILT</h3>
              <div className="flex items-baseline space-x-2">
                <span className="text-3xl font-bold text-slate-800">12</span>
                <span className="text-sm text-slate-500 font-medium">Footprints</span>
              </div>
              <p className="text-xs text-slate-400 mt-2">Drone CV segmented</p>
            </div>

            <div className="bg-white p-6 rounded-2xl shadow-sm border border-slate-200/60 hover:shadow-md transition-shadow">
              <h3 className="text-sm font-semibold text-slate-500 mb-1">PLANAR TOPOLOGY</h3>
              <div className="flex items-baseline space-x-2">
                <span className="text-3xl font-bold text-emerald-600">100.0%</span>
              </div>
              <p className="text-xs text-slate-400 mt-2">0 invalid • 0 overlaps</p>
            </div>

            <div className="bg-white p-6 rounded-2xl shadow-sm border border-red-200 hover:shadow-md transition-shadow relative overflow-hidden">
              <div className="absolute top-0 left-0 w-1 h-full bg-red-500"></div>
              <h3 className="text-sm font-semibold text-slate-500 mb-1">BOUNDARY CONFLICTS</h3>
              <div className="flex items-baseline space-x-2">
                <span className="text-3xl font-bold text-red-600">4</span>
                <span className="text-sm text-red-500 font-medium">Breaches</span>
              </div>
              <p className="text-xs text-slate-400 mt-2">High risk • Needs triage</p>
            </div>
          </div>

          {/* Map Section */}
          <div className="bg-white rounded-2xl shadow-sm border border-slate-200/60 flex flex-col h-[600px] overflow-hidden">
            <div className="p-4 border-b border-slate-100 flex justify-between items-center bg-slate-50/50">
              <h3 className="font-semibold text-slate-700 flex items-center space-x-2">
                <MapIcon className="w-4 h-4 text-indigo-500" />
                <span>Live Spatial Overview</span>
              </h3>
              <div className="flex space-x-4 text-xs font-medium text-slate-500">
                <span className="flex items-center"><div className="w-2 h-2 rounded-full bg-indigo-500 mr-2"></div> Parcels</span>
                <span className="flex items-center"><div className="w-2 h-2 rounded-full bg-red-500 mr-2"></div> Conflicts</span>
              </div>
            </div>
            
            <div className="flex-1 relative bg-slate-100">
              <Map
                initialViewState={{
                  longitude: 80.2090, // Adjusted to Chennai roughly
                  latitude: 13.0489,
                  zoom: 14
                }}
                mapStyle={MAP_STYLE as any}
              >
                <NavigationControl position="top-right" />
                
                {parcels && (
                  <Source id="parcels" type="geojson" data={parcels}>
                    <Layer
                      id="parcels-fill"
                      type="fill"
                      paint={{
                        "fill-color": "#4f46e5", // Indigo 600
                        "fill-opacity": 0.15
                      }}
                    />
                    <Layer
                      id="parcels-line"
                      type="line"
                      paint={{
                        "line-color": "#4338ca", // Indigo 700
                        "line-width": 2
                      }}
                    />
                  </Source>
                )}
              </Map>
            </div>
          </div>

        </main>
      </div>
    </div>
  );
}
