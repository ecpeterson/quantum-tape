"use strict";
// The overview diagrams render observations recorded by Python.
const ink = "#282641", dim = "#666c83", purple = "#6045d9", aqua = "#007f70";
const orange = "#bf4d18", lilac = "#ede9ff", mint = "#daf7ef", hair = "#d9dbea";
const white = "#fff", mod = (n,w) => (n % w + w) % w;
const txt = (x,y,s,c=ink,size=14,w=500,anchor="middle",mono=false) =>
  `<text x="${x}" y="${y}" fill="${c}" font-size="${size}" font-weight="${w}"
    text-anchor="${anchor}" dominant-baseline="central"${mono?' style="font-family:var(--mono)"':""}>${s}</text>`;
const dot = (x,y,r,fill,stroke="none",sw=1) =>
  `<circle cx="${x}" cy="${y}" r="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`;
const box = (x,y,w,h,r,fill,stroke="none",sw=1) =>
  `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}" stroke="${stroke}" stroke-width="${sw}"/>`;
const path = (d,stroke,sw=2,dash="") =>
  `<path d="${d}" fill="none" stroke="${stroke}" stroke-width="${sw}" stroke-linecap="round"
    stroke-linejoin="round" stroke-dasharray="${dash}"/>`;
const tag = (x,y,s,bg=ink,fg=white,width=48) =>
  box(x-width/2,y-14,width,28,6,bg) + txt(x,y,s,fg,14,650);
const colors = [purple, "#1872c5", "#9042b0", "#3955a0"];
const qColor = q => colors[q%colors.length];
const ops = ["·", "H", "MR", "CS", "T"];
const sequence = n => Array.from({length:n},(_,i)=>i);
