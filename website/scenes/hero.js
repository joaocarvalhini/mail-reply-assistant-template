import { messageSurface } from '../components/message.js';

// WebGL supplies the physical carrier, bevels and light. A projected DOM surface
// keeps the email as crisp as the rest of the site and matches its workflow twin.
export async function mountHero(host, figure, {onReady=()=>{}}={}) {
  const T = await import('../vendor/three.module.min.js');
  await document.fonts.ready;
  const css=getComputedStyle(document.documentElement),color=name=>css.getPropertyValue(name).trim();
  const originalParent=host.parentNode,placeholder=document.querySelector('#hero-object'),stage=document.querySelector('.hero-stage');
  const nextSection=stage.nextElementSibling;
  const workflow=document.querySelector('.workflow'),paperElement=document.querySelector('#message-object'),sticky=document.querySelector('.workflow-sticky');
  const renderer=new T.WebGLRenderer({alpha:true,antialias:true,powerPreference:'low-power'});
  let dpr=Math.min(devicePixelRatio,1.5);
  renderer.setPixelRatio(dpr);renderer.setClearColor(0,0);renderer.outputColorSpace=T.SRGBColorSpace;
  renderer.toneMapping=T.ACESFilmicToneMapping;renderer.toneMappingExposure=1.03;
  // Native clipping follows document scroll even before the next JS frame.
  // Only this layer is clipped; the hero's atmosphere and layout are untouched.
  const territory=document.createElement('div');territory.className='hero-scene-clip';stage.append(territory);
  host.classList.add('is-portal');territory.append(host);host.append(renderer.domElement);
  const surface=document.createElement('div');surface.className='message-object hero-paper-projection';surface.innerHTML=messageSurface();
  surface.querySelectorAll('[id]').forEach(el=>{el.dataset.surfaceId=el.id;el.removeAttribute('id')});
  surface.setAttribute('aria-hidden','true');surface.inert=true;host.append(surface);
  const surfaceLabel=surface.querySelector('[data-surface-id="message-label"]');let surfaceMode=null;
  const scene=new T.Scene(),camera=new T.PerspectiveCamera(35,1,.1,40);camera.position.z=10;camera.updateMatrixWorld();
  const root=new T.Group(),carrier=new T.Group(),letter=new T.Group();root.add(carrier,letter);scene.add(root);
  const geometries=[],materials=[];
  const material=options=>{const m=new T.MeshStandardMaterial(options);materials.push(m);return m};
  const cold=new T.Color(color('--accent')),warm=new T.Color(color('--review'));
  const studio=document.createElement('canvas');studio.width=512;studio.height=256;const paint=studio.getContext('2d');
  const gradient=paint.createLinearGradient(0,0,0,256);gradient.addColorStop(0,'#aab7c5');gradient.addColorStop(.4,'#263b4c');gradient.addColorStop(1,'#020609');paint.fillStyle=gradient;paint.fillRect(0,0,512,256);
  paint.fillStyle='#f6f3e9';paint.fillRect(55,0,65,180);paint.fillRect(240,45,12,130);paint.fillStyle='#86c2db';paint.fillRect(360,0,80,160);
  const envTexture=new T.CanvasTexture(studio);envTexture.mapping=T.EquirectangularReflectionMapping;envTexture.colorSpace=T.SRGBColorSpace;
  const generator=new T.PMREMGenerator(renderer),environment=generator.fromEquirectangular(envTexture);scene.environment=environment.texture;generator.dispose();envTexture.dispose();
  scene.add(new T.HemisphereLight('#ecf1ed','#101e2d',1.6));
  const key=new T.DirectionalLight('#fff4df',3.5);key.position.set(-3,5,5);scene.add(key);
  const rim=new T.DirectionalLight('#85c9f0',2.8);rim.position.set(4,2,-1);scene.add(rim);
  const fill=new T.DirectionalLight('#b8cbe1',1);fill.position.set(2,-1,6);scene.add(fill);
  const body=material({color:'#26343f',metalness:.82,roughness:.32,envMapIntensity:1.15});
  const fold=material({color:'#4b5a65',metalness:.85,roughness:.29,envMapIntensity:1.1});
  const lower=material({color:'#2d3b45',metalness:.83,roughness:.34,envMapIntensity:1.2});
  function polygon(points,mat,z,depth=.065,bevel=.035){
    const shape=new T.Shape();shape.moveTo(...points[0]);points.slice(1).forEach(p=>shape.lineTo(...p));shape.closePath();
    const g=new T.ExtrudeGeometry(shape,{depth,bevelEnabled:true,bevelThickness:bevel,bevelSize:bevel,bevelSegments:5,steps:1});geometries.push(g);
    const mesh=new T.Mesh(g,mat);mesh.position.z=z;carrier.add(mesh);return mesh;
  }
  polygon([[-2.25,-1.4],[2.25,-1.4],[2.25,1.3],[-2.25,1.3]],body,-.2,.12,.055);
  const flap=polygon([[-2.25,0],[2.25,0],[0,-1.55]],fold,-.11);flap.position.y=1.3;
  polygon([[-2.25,-1.4],[.16,-.17],[-2.25,1.3]],fold,.19);
  polygon([[2.25,-1.4],[-.16,-.17],[2.25,1.3]],body,.2);
  polygon([[-2.25,-1.4],[2.25,-1.4],[.08,-.04],[-.08,-.04]],lower,.3,.07,.035);
  // Slightly bowed sheet metal produces a moving reflection across each fold.
  // The boundary stays fixed, so the folds still meet at the envelope seams.
  function curvedFold(a,b,c,z,mat,bow){
    const positions=[],normals=[],uvs=[],segments=18;
    const du=new T.Vector3(),dv=new T.Vector3(),normal=new T.Vector3();
    const vertex=(u,v)=>{const w=1-u-v;positions.push(a[0]*w+b[0]*u+c[0]*v,a[1]*w+b[1]*u+c[1]*v,z+27*u*v*w*bow);uvs.push(u,v);du.set(b[0]-a[0],b[1]-a[1],27*bow*v*(1-2*u-v));dv.set(c[0]-a[0],c[1]-a[1],27*bow*u*(1-u-2*v));normal.crossVectors(du,dv).normalize();normals.push(normal.x,normal.y,normal.z)};
    for(let i=0;i<segments;i++)for(let j=0;j<segments-i;j++){
      vertex(i/segments,j/segments);vertex((i+1)/segments,j/segments);vertex(i/segments,(j+1)/segments);
      if(j<segments-i-1){vertex((i+1)/segments,j/segments);vertex((i+1)/segments,(j+1)/segments);vertex(i/segments,(j+1)/segments)}
    }
    const g=new T.BufferGeometry();g.setAttribute('position',new T.Float32BufferAttribute(positions,3));g.setAttribute('normal',new T.Float32BufferAttribute(normals,3));g.setAttribute('uv',new T.Float32BufferAttribute(uvs,2));geometries.push(g);carrier.add(new T.Mesh(g,mat));
  }
  curvedFold([-2.25,-1.4],[.16,-.17],[-2.25,1.3],.293,fold,.055);
  curvedFold([2.25,-1.4],[2.25,1.3],[-.16,-.17],.303,body,.055);
  curvedFold([-2.25,-1.4],[2.25,-1.4],[0,-.04],.41,lower,.085);
  function stroke(points,opacity=.5){
    const g=new T.BufferGeometry().setFromPoints(points.map(p=>new T.Vector3(...p)));geometries.push(g);
    const mat=new T.LineBasicMaterial({color:'#c0d4de',transparent:true,opacity});materials.push(mat);
    carrier.add(new T.Line(g,mat));
  }
  stroke([[-2.18,-1.34,.407],[0,-.015,.407],[2.18,-1.34,.407]],.2);
  stroke([[-2.25,1.3,.33],[-2.25,-1.4,.41],[2.25,-1.4,.41],[2.25,1.3,.33]],.23);
  stroke([[1,-.65,.53],[.73,-.85,.53],[1,-1.05,.53],[.73,-.85,.53],[1.22,-.85,.53],[1.4,-.9,.53],[1.49,-1.04,.53]],.75);
  const stripG=new T.BoxGeometry(.55,.018,.012);geometries.push(stripG);
  const stripM=new T.MeshBasicMaterial({color:cold});materials.push(stripM);
  const strip=new T.Mesh(stripG,stripM);strip.position.set(-1.55,-1.1,.51);carrier.add(strip);
  function rounded(w,h,r){
    const x=-w/2,y=-h/2,s=new T.Shape();s.moveTo(x+r,y);s.lineTo(x+w-r,y);s.quadraticCurveTo(x+w,y,x+w,y+r);s.lineTo(x+w,y+h-r);s.quadraticCurveTo(x+w,y+h,x+w-r,y+h);s.lineTo(x+r,y+h);s.quadraticCurveTo(x,y+h,x,y+h-r);s.lineTo(x,y+r);s.quadraticCurveTo(x,y,x+r,y);return s;
  }
  const paperG=new T.ExtrudeGeometry(rounded(4.02,3.52,.05),{depth:.042,bevelEnabled:true,bevelThickness:.014,bevelSize:.012,bevelSegments:4,steps:1});geometries.push(paperG);
  const paperMat=material({color:'#c3ccc6',roughness:.68,metalness:.1});letter.add(new T.Mesh(paperG,paperMat));
  const back=new T.Mesh(paperG,material({color:'#7b8c91',roughness:.45,metalness:.4}));back.position.set(.024,-.03,-.055);letter.add(back);

  let disposed=false,raf=0,layout=null,mode='email',pointerX=0,pointerY=0,targetX=0,targetY=0,last=0,lastPaint=0,elapsed=0,average=16.7,slow=0;
  let entryAtTop=null,entryTime=0,announced=false;
  const clamp=(v,a=0,b=1)=>Math.max(a,Math.min(b,v)),ease=v=>v*v*(3-2*v);
  const corners=[new T.Vector3(-2,1.75,.055),new T.Vector3(2,1.75,.055),new T.Vector3(2,-1.75,.055),new T.Vector3(-2,-1.75,.055)];
  const projected=corners.map(()=>new T.Vector3());
  const boundPoint=new T.Vector3();
  function measure(){
    const r=placeholder.getBoundingClientRect(),header=parseFloat(css.getPropertyValue('--header-h'));
    const visualStyle=getComputedStyle(figure);
    const pin=sticky.getBoundingClientRect(),stageRect=workflow.querySelector('.workflow-scene').getBoundingClientRect();
    const size=Math.min(innerWidth*.7,840),pw=paperElement.offsetWidth,ph=paperElement.offsetHeight;
    // This range drives the conceptual handoff, not the scene's safe lifetime.
    layout={size,left:r.left,top:r.top+scrollY,width:r.width,height:r.height,scale:parseFloat(visualStyle.getPropertyValue('--hero-scene-scale'))||1,offsetY:parseFloat(visualStyle.getPropertyValue('--hero-scene-offset-y'))||0,start:stage.offsetTop,end:stage.offsetTop+stage.offsetHeight-header,targetX:stageRect.left+stageRect.width*.5,targetY:header+stageRect.top-pin.top+stageRect.height*.5,targetWidth:pw,targetHeight:ph};
    host.style.width=size+'px';host.style.height=size+'px';host.style.overflow='hidden';renderer.setSize(size,size,false);
    surface.style.setProperty('--projection-width',pw+'px');surface.style.setProperty('--projection-height',ph+'px');request();
  }
  function sceneBottom(hostTop){
    // Project conservative bounds of every visible mesh, including the carrier
    // as it drops. The host also clips to its canvas, so nothing paints below it.
    root.updateWorldMatrix(true,true);
    let bottom=-Infinity;
    root.traverseVisible(object=>{
      const geometry=object.geometry;if(!geometry)return;
      if(!geometry.boundingBox)geometry.computeBoundingBox();
      const {min,max}=geometry.boundingBox;
      for(const x of [min.x,max.x])for(const y of [min.y,max.y])for(const z of [min.z,max.z]){
        boundPoint.set(x,y,z).applyMatrix4(object.matrixWorld).project(camera);
        bottom=Math.max(bottom,(1-boundPoint.y)*layout.size/2);
      }
    });
    return hostTop+Math.min(layout.size,bottom);
  }
  // Perspective homography: map the four real 3D paper corners to an HTML plane.
  function projectSurface(){
    letter.updateWorldMatrix(true,false);
    const p=projected.map((v,i)=>{v.copy(corners[i]).applyMatrix4(letter.matrixWorld).project(camera);return{x:(v.x+1)*layout.size/2,y:(1-v.y)*layout.size/2}});
    const dx1=p[1].x-p[2].x,dx2=p[3].x-p[2].x,dx3=p[0].x-p[1].x+p[2].x-p[3].x;
    const dy1=p[1].y-p[2].y,dy2=p[3].y-p[2].y,dy3=p[0].y-p[1].y+p[2].y-p[3].y;
    const den=dx1*dy2-dx2*dy1,g=(dx3*dy2-dx2*dy3)/den,h=(dx1*dy3-dx3*dy1)/den;
    const a=p[1].x-p[0].x+g*p[1].x,b=p[3].x-p[0].x+h*p[3].x,d=p[1].y-p[0].y+g*p[1].y,e=p[3].y-p[0].y+h*p[3].y;
    const w=layout.targetWidth,height=layout.targetHeight;
    surface.style.transform=`matrix3d(${a/w},${d/w},0,${g/w},${b/height},${e/height},0,${h/height},0,0,1,0,${p[0].x},${p[0].y},0,1)`;
  }
  function frame(now){
    raf=0;if(disposed||document.hidden||!layout)return;
    const interval=1000/60,since=now-lastPaint;if(since<interval){raf=requestAnimationFrame(frame);return}lastPaint=now-since%interval;
    const dt=last?Math.min(50,now-last):16.7;last=now;elapsed+=dt/1000;
    const distance=scrollY-layout.start,range=Math.max(1,layout.end-layout.start);
    // Browser scroll positions round to device pixels. Finish the handover at
    // the same pixel as the hero's last row, including fractional layout sizes.
    const progress=distance>=range-1?1:clamp(distance/range),transfer=ease(progress);
    const handoff=progress>=1||workflow.classList.contains('is-manual')&&progress>.98;
    workflow.style.setProperty('--arrival',handoff?'1':'0');figure.style.setProperty('--depart',String(transfer));
    const visible=!handoff&&scrollY+innerHeight>layout.top-100;
    host.style.visibility=visible?'visible':'hidden';
    if(!visible){entryTime=900;figure.dataset.entry='settled';return}
    if(entryAtTop===null)entryAtTop=progress<.03;
    // Warm the first WebGL draw invisibly; shader setup must not consume the
    // beginning of the entrance or jump its clock on the next visible frame.
    entryTime=entryAtTop?Math.min(900,entryTime+(announced?dt:0)):900;
    const entry=clamp(entryTime/900),entryOffset=Math.pow(1-entry,3)*(1-transfer);
    figure.dataset.entry=entry<1?'entering':'settled';
    pointerX+=(targetX-pointerX)*.055;pointerY+=(targetY-pointerY)*.055;
    const originY=layout.top+layout.height/2+24+layout.offsetY-Math.min(scrollY,layout.start);
    const x=(layout.left+layout.width*.49)*(1-transfer)+layout.targetX*transfer;
    const destinationY=layout.targetY+Math.max(0,layout.end-scrollY)*ease(clamp((progress-.65)/.35));
    const y=originY*(1-transfer)+destinationY*transfer+Math.sin(transfer*Math.PI)*14;
    const hostTop=y-layout.size/2+90*entryOffset;
    const width=Math.min(layout.width*.68,465)*layout.scale*(1-transfer)+layout.targetWidth*transfer;
    const fov=layout.size/(2*Math.tan(35*Math.PI/360));
    const scale=width*10/((4.5*(1-transfer)+4*transfer)*fov+width*.055);
    root.scale.setScalar(scale*(1-.06*entryOffset));
    root.rotation.set(-.1*(1-transfer)+.045*entryOffset,(-.31+pointerX*.14)*(1-transfer)-.12*entryOffset,(-.065+Math.sin(elapsed*.36)*.009)*(1-transfer)+.035*entryOffset);
    letter.position.set(0,(layout.width<600?1.1:.88)*(1-transfer),.06);root.position.y=Math.sin(elapsed*.65)*.025*(1-transfer)+pointerY*.025*(1-transfer);
    carrier.position.y=-.65-5.2*ease(clamp(transfer/.8));carrier.scale.setScalar(1-transfer*.3);carrier.visible=transfer<.85;
    flap.rotation.x=Math.PI;flap.position.z=-.2;
    // Finish 24 px before the *geometry* can reach the next section's territory.
    // Read both boundaries live: section padding, viewport height and the size
    // of the hero alone cannot establish when a fixed scene would overlap.
    const boundary=Math.min(stage.getBoundingClientRect().bottom,nextSection.getBoundingClientRect().top);
    const exit=ease(clamp((boundary-sceneBottom(hostTop)-24)/160));
    host.style.opacity=String(ease(clamp(entryTime/220))*exit);
    // Compute safety before this extra rise, keeping the bound conservative.
    host.style.transform=`translate3d(${x-layout.size/2+48*entryOffset}px,${hostTop-(1-exit)*60}px,0)`;
    // Solid folds move out of the way; no transparent overlapping triangles.
    const foldY=carrier.position.y+1.3*carrier.scale.y;
    const foldMid=carrier.position.y-.04*carrier.scale.y;
    const side=clamp((1.75-foldY+letter.position.y)/3.5)*100,mid=clamp((1.75-foldMid+letter.position.y)/3.5)*100;
    surface.style.clipPath=`polygon(0 0,100% 0,100% ${side}%,50% ${mid}%,0 ${side}%)`;
    const shownMode=progress>.12?'email':mode;
    if(shownMode!==surfaceMode){surfaceMode=shownMode;surface.style.setProperty('--draft',shownMode==='draft'?'1':'0');surfaceLabel.textContent=shownMode==='draft'?'RASCUNHO · POR REVER':'EMAIL RECEBIDO';stripM.color.copy(shownMode==='draft'?warm:cold)}
    renderer.render(scene,camera);projectSurface();figure.classList.add('webgl-ready');
    if(!announced){announced=true;last=lastPaint=0;onReady()}
    figure.dataset.webglFrames=String(Number(figure.dataset.webglFrames||0)+1);figure.dataset.drawCalls=String(renderer.info.render.calls);figure.dataset.triangles=String(renderer.info.render.triangles);figure.dataset.dpr=String(dpr);
    average=average*.97+dt*.03;slow=average>23?slow+1:0;
    if(slow>100&&dpr>1){dpr=1;renderer.setPixelRatio(dpr);renderer.setSize(layout.size,layout.size,false);slow=0}
    raf=requestAnimationFrame(frame);
  }
  function request(){if(!disposed&&!raf&&!document.hidden)raf=requestAnimationFrame(frame)}
  function pointer(event){const r=figure.getBoundingClientRect();targetX=(event.clientX-r.left)/r.width-.5;targetY=(event.clientY-r.top)/r.height-.5;request()}
  function leave(){targetX=targetY=0}
  function visibility(){last=lastPaint=0;if(document.hidden){cancelAnimationFrame(raf);raf=0}else request()}
  function contextLost(event){event.preventDefault();figure.dataset.renderer='fallback';dispose()}
  const observer=new ResizeObserver(measure);observer.observe(placeholder);observer.observe(paperElement);
  figure.addEventListener('pointermove',pointer);figure.addEventListener('pointerleave',leave);
  window.addEventListener('scroll',request,{passive:true});window.addEventListener('resize',measure,{passive:true});document.addEventListener('visibilitychange',visibility);renderer.domElement.addEventListener('webglcontextlost',contextLost);
  function dispose(){
    if(disposed)return;disposed=true;cancelAnimationFrame(raf);observer.disconnect();
    figure.removeEventListener('pointermove',pointer);figure.removeEventListener('pointerleave',leave);window.removeEventListener('scroll',request);window.removeEventListener('resize',measure);document.removeEventListener('visibilitychange',visibility);renderer.domElement.removeEventListener('webglcontextlost',contextLost);
    geometries.forEach(g=>g.dispose());materials.forEach(m=>m.dispose());environment.dispose();renderer.dispose();renderer.domElement.remove();surface.remove();
    originalParent.append(host);territory.remove();host.removeAttribute('style');host.classList.remove('is-portal');figure.classList.remove('webgl-ready');delete figure.dataset.entry;workflow.style.removeProperty('--arrival');figure.style.removeProperty('--depart');
  }
  measure();figure.dataset.renderer='webgl';request();
  return{setMode(next){mode=next;request()},dispose};
}
