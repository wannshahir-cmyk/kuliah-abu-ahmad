/* Kiraan pelawat (GoatCounter, tanpa cookies). Dimasukkan ke semua halaman oleh
   scripts/seo.py semasa laman diterbitkan. Selagi KOD kosong, tiada apa dikira.
   Selain halaman yang dibuka, ini turut mengira:
     buka-kuliah-…, buka-bahagian-…, dengar-…, muat-turun-…, pdf-…, shopee-…, whatsapp-…, telegram-…
   Pada papan pemuka, taip perkataan itu dalam kotak tapisan untuk lihat jumlahnya. */
{
const KOD='kuliahabuahmad';
if(KOD){
  const giliran=[];
  const hantar=(path,title)=>{
    const g=window.goatcounter;
    if(g&&g.count)g.count({path,title,event:true});else giliran.push([path,title]);
  };
  const ringkas=e=>e?e.textContent.replace(/\s+/g,' ').trim().slice(0,150):'';
  const slug=s=>s.toLowerCase().normalize('NFKD').replace(/[^a-z0-9]+/g,'-').replace(/^-|-$/g,'').slice(0,60);

  // Di mana butang itu ditekan: panel laman utama, item senarai, atau halaman ini
  const tempat=el=>{
    const panel=el.closest('#ovB'),li=el.closest('li');
    if(panel)return ringkas(panel.querySelector('.bkp div[style],div[style]'))||ringkas(document.getElementById('ovT'));
    const bahagian=li&&ringkas(li.querySelector('h3'));
    const h1=ringkas(document.querySelector('h1'));
    return bahagian?h1+' · '+bahagian:h1||document.title;
  };
  // "…/kuliahabuahmad-206/2024-04-23-surah.mp3" -> "206"; Tanya Syeikh -> nama fail
  const idAudio=u=>{
    const m=/\/kuliahabuahmad-(\w+)\/([^/?#]+?)(?:\.mp3)?(?:[?#]|$)/.exec(u||'');
    return m?(m[1]==='tanyasyeikh'?'tanya-'+m[2]:'kuliah-'+m[1]):slug(tempat(document.body));
  };

  // Laman utama memanggil kira() apabila panel kuliah dibuka
  const awal=window.kiraGiliran||[];
  window.kiraGiliran={push:x=>hantar(x[0],x[1])};
  awal.forEach(x=>hantar(x[0],x[1]));

  // 'play' tidak menggelembung, jadi tangkap dari atas. Sekali bagi setiap rakaman.
  const sudah=new Set();
  document.addEventListener('play',e=>{
    if(e.target.tagName!=='AUDIO')return;
    const id=idAudio(e.target.currentSrc||e.target.src);
    if(sudah.has(id))return;
    sudah.add(id);hantar('dengar-'+id,tempat(e.target));
  },true);

  const klik=e=>{
    if(e.type==='auxclick'&&e.button!==1)return;
    // Kad laman utama yang membuka bahagiannya di situ juga (kelas, tentang Abu Ahmad …)
    const kd=e.target.closest('button.kd[data-pn]');
    if(kd&&kd.getAttribute('aria-expanded')==='false')hantar('buka-bahagian-'+kd.dataset.pn,ringkas(kd.querySelector('b')));
    const a=e.target.closest('a[href]');
    if(!a)return;
    const h=a.hostname.replace(/^www\./,''),t=tempat(a),label=ringkas(a);
    if(/\.mp3$/i.test(a.pathname))hantar('muat-turun-'+idAudio(a.href),t);
    else if(/\.pdf$/i.test(a.pathname))hantar('pdf-'+slug(a.pathname.split('/').pop().replace(/\.pdf$/i,'')),t);
    else if(h==='shopee.com.my')hantar('shopee-'+(a.closest('footer')?'kedai':slug(t)),label+' · '+t);
    else if(h==='wa.me'){
      // Tanpa nombor telefon = butang "Jemput rakan"
      if(a.pathname==='/')hantar('whatsapp-kongsi','Kongsi di WhatsApp');
      else{
        // Kad kelas: guna id kad, sebab dua kelas Iqra' mempunyai tajuk yang sama
        const k=a.closest('article.kc');
        hantar('whatsapp-'+(k?'kelas-'+k.id:slug(t)),label+' · '+(k?ringkas(k.querySelector('h3')):t));
      }
    }
    else if(h==='t.me')hantar(a.pathname.startsWith('/share')?'telegram-kongsi':'telegram-'+slug(a.pathname),label);
  };
  document.addEventListener('click',klik,true);
  document.addEventListener('auxclick',klik,true);

  const s=document.createElement('script');
  s.async=true;s.src='https://gc.zgo.at/count.v5.js';s.crossOrigin='anonymous';
  s.integrity='sha384-atnOLvQb9t+jTSipvd75X2yginT4PjVbqDdlJAmxMm+wYElFmeR6EmLP5bYeoRVQ';
  s.dataset.goatcounter='https://'+KOD+'.goatcounter.com/count';
  s.onload=()=>giliran.splice(0).forEach(x=>hantar(x[0],x[1]));
  document.head.append(s);
}
}
