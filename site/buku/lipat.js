/* Lipatan tajuk pada halaman buku: tekan tajuk untuk buka atau tutup isinya.
   Hanya tajuk besar dan tajuk di bawahnya (h2, h3) yang dilipat. Tajuk lebih
   kecil (h4, h5), Soalan dan Jawapan terus nampak bila tajuknya dibuka.
   Teks penuh kekal dalam HTML (untuk Google, dan jika JavaScript gagal);
   skrip ini hanya menyusunnya ke dalam lipatan selepas halaman dimuatkan. */
{
const art=document.querySelector('article');
const teks=e=>e.textContent.replace(/\s+/g,' ').trim();
const buat=(tag,kelas)=>{const e=document.createElement(tag);if(kelas)e.className=kelas;return e};
const akar={aras:1,badan:art,induk:null};
const semua=[];
const KUNCI='lipat:'+location.pathname;

// label dalam isi kandungan, contohnya "Kebatilan Pertama: Cubaan Untuk ..."
const label={};
document.querySelectorAll('.toc a[href^="#"]').forEach(a=>label[decodeURIComponent(a.hash.slice(1))]=teks(a));

const set=(n,buka)=>{
  n.buka=buka;n.btn.setAttribute('aria-expanded',buka);
  // "until-found": carian pelayar (Ctrl+F) masih menjumpai teks yang dilipat
  if(buka)n.badan.removeAttribute('hidden');else n.badan.setAttribute('hidden','until-found');
};
const simpan=()=>{
  try{sessionStorage.setItem(KUNCI,semua.map(n=>n.buka?1:0).join(''))}catch(e){}
  if(bSemua)bSemua.textContent=semua.every(n=>n.buka)?'Tutup semua':'Buka semua';
};
let bSemua=null;

const nod=(aras,h,induk,kotak)=>{
  const n={aras,induk,anak:0,kotak:kotak||buat('section','lp'),badan:buat('div','lp-b'),kepala:buat('div','lp-h'),btn:buat('button')};
  n.kotak.classList.add('lp');
  n.btn.type='button';n.badan.id='lp-'+semua.length;n.btn.setAttribute('aria-controls',n.badan.id);
  const x=buat('span','lp-x'),no=h.querySelector('.no'),sup=[...h.querySelectorAll('sup')];
  sup.forEach(s=>s.remove());
  if(no)n.btn.append(no);
  x.append(...h.childNodes);n.btn.append(x);h.append(n.btn,...sup);
  n.kepala.append(h);n.kotak.append(n.kepala,n.badan);
  n.kepala.addEventListener('click',e=>{if(e.target.closest('a'))return;set(n,!n.buka);simpan()});
  n.badan.addEventListener('beforematch',()=>{set(n,true);simpan()});
  induk.badan.append(n.kotak);induk.anak=(induk.anak||0)+1;
  semua.push(n);
  return n;
};

const mula=()=>{
  const isi=[...art.children];
  const kepalaSoal=e=>e.matches('section.qa')?e.querySelector('h3'):null;
  const aras=e=>/^H[2-5]$/.test(e.tagName)?+e.tagName[1]:kepalaSoal(e)?3:0;
  const LIPAT=3;
  const pertama=isi.findIndex(aras);
  if(pertama<0)return;
  const tajuk=isi.filter(aras);
  const petunjuk=buat('div','lp-bar');
  art.insertBefore(petunjuk,isi[pertama]);
  let kini=akar;
  // rujukan nota kaki, dikira sebelum apa-apa dipindahkan
  const punca=ol=>[...ol.querySelectorAll('a.bk')].map(a=>document.getElementById(decodeURIComponent(a.hash.slice(1)))).filter(Boolean);

  for(let i=pertama;i<isi.length;i++){
    const e=isi[i],a=aras(e);
    if(a){
      const soal=kepalaSoal(e);
      // "Kebatilan Pertama" + tajuk penuhnya di baris bawah = satu lipatan sahaja
      if(!soal&&kini!==akar&&a>kini.aras&&!kini.badan.childNodes.length&&!kini.kecil){
        const t=tajuk.indexOf(e),lepas=tajuk[t+1];
        const gabung=label[kini.h.id]===kini.nama+': '+teks(e);
        const tunggal=!lepas||aras(lepas)<=kini.aras;
        if(gabung||(tunggal&&a<=LIPAT)){e.classList.add('lp-s');kini.kepala.append(e);kini.kecil=true;continue}
      }
      if(a>LIPAT&&kini!==akar){kini.badan.append(e);continue}
      while(kini.aras>=a)kini=kini.induk;
      const h=soal||e,nama=teks(h);
      if(soal){
        const asal=[...h.parentNode.children].filter(x=>x!==h),bekas=h.parentNode;
        kini=nod(a,h,kini,e);e.classList.add('lp-q');
        kini.badan.append(...asal);if(bekas!==e)bekas.remove();
      }else kini=nod(a,h,kini);
      kini.h=h;kini.nama=nama;
      continue;
    }
    // senarai nota yang dikongsi beberapa tajuk: lipatan "Nota kaki" sendiri
    const ol=e.matches('ol.notes')?e:e.querySelector(':scope>ol.notes');
    if(ol&&kini!==akar){
      const p=punca(ol);let n=kini;
      while(n!==akar&&!p.every(x=>n.kotak.contains(x)))n=n.induk;
      if(p.length&&n!==kini){
        if(ol!==e)kini.badan.append(e);
        const h=buat('h'+(n.aras+1));h.textContent='Nota kaki';
        const k=nod(n.aras+1,h,n);k.h=h;k.nama='Nota kaki';k.badan.append(ol);
        continue;
      }
    }
    kini.badan.append(e);
  }

  // bahagian yang panjang: butang tutup di hujungnya, supaya tidak perlu tatal ke atas
  semua.forEach(n=>{
    if(n.anak||n.badan.textContent.length<2000)return;
    const b=buat('button','lp-t');b.type='button';b.textContent='Tutup bahagian ini';
    b.onclick=()=>{set(n,false);simpan();n.kepala.scrollIntoView({block:'start',behavior:'instant'});n.btn.focus({preventScroll:true})};
    n.badan.append(b);
  });

  const nota=buat('span');nota.textContent='Tekan tajuk untuk buka atau tutup.';
  bSemua=buat('button');bSemua.type='button';
  bSemua.onclick=()=>{const b=!semua.every(n=>n.buka);semua.forEach(n=>set(n,b));simpan()};
  petunjuk.append(nota,bSemua);

  // muat semula halaman: kekalkan apa yang sudah dibuka
  let lama='';try{lama=sessionStorage.getItem(KUNCI)||''}catch(e){}
  if(lama.length!==semua.length)lama='';
  semua.forEach((n,i)=>set(n,lama?lama[i]==='1':i===0));

  const bukaKe=id=>{
    const e=id&&document.getElementById(id);
    if(!e||!art.contains(e))return null;
    semua.forEach(n=>{if(n.kotak.contains(e))set(n,true)});
    simpan();
    return e;
  };
  const hash=()=>{try{return decodeURIComponent(location.hash.slice(1))}catch(e){return ''}};
  document.addEventListener('click',e=>{
    const a=e.target.closest('a[href^="#"]');
    if(a)bukaKe(decodeURIComponent(a.hash.slice(1)));
  },true);
  const pergi=()=>{const e=bukaKe(hash());if(e)requestAnimationFrame(()=>e.scrollIntoView({block:'start',behavior:'instant'}))};
  addEventListener('hashchange',pergi);
  const nav=performance.getEntriesByType('navigation')[0];
  if(nav&&nav.type!=='navigate')bukaKe(hash());else pergi();
  simpan();
};
if(art)mula();
}
