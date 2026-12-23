/* The shop as a 3D map: a ball per service, a line per "this one calls that one", dots for requests.
   A ball turns pink and grows as its requests fail or slow down, so you can watch trouble travel up
   from its cause to the customer. Everything shown comes from the case's own metrics. */
{
const PLACES={web:[0,0,0],search:[-.62,1,.5],recommendations:[.6,1,-.4],accounts:[-.82,2,-.3],checkout:[0,2,.4],inventory:[.8,2,.2],
  notifications:[-.42,3,-.7],pricing:[.34,3,-.3],'inventory-db':[.86,3,.2],orders:[-.84,4,.1],payments:[-.28,4,.5],shipping:[.3,4,.4],tax:[.84,4,-.3],
  'orders-db':[-.84,5,.1],cardnet:[-.28,5,.5],parcelnet:[.32,5,.4]};
const CALLS=[['web','search'],['web','recommendations'],['web','accounts'],['web','checkout'],['web','inventory'],['web','pricing'],['checkout','notifications'],['checkout','inventory'],
  ['checkout','pricing'],['checkout','orders'],['checkout','payments'],['checkout','shipping'],['pricing','tax'],['inventory','inventory-db'],['accounts','orders'],['orders','orders-db'],
  ['payments','cardnet'],['shipping','parcelnet']];
const UNSEEN=new Set(['orders-db','inventory-db','cardnet','parcelnet']);
const DOTS=7;

self.makeMap=(box,labels)=>{
  if(!self.THREE)return null;
  let renderer;
  try{renderer=new THREE.WebGLRenderer({antialias:true,alpha:true})}catch{return null}
  const still=matchMedia('(prefers-reduced-motion:reduce)').matches;
  renderer.setPixelRatio(Math.min(devicePixelRatio,2));
  renderer.domElement.setAttribute('aria-hidden','true');
  box.prepend(renderer.domElement);
  const scene=new THREE.Scene(),camera=new THREE.PerspectiveCamera(32,1,.1,100),world=new THREE.Group();
  scene.add(world,new THREE.HemisphereLight(0xcfdcff,0x0b1f4b,.45));
  const sun=new THREE.DirectionalLight(0xffffff,.75);sun.position.set(-4,6,8);scene.add(sun);

  const glow=(()=>{const c=document.createElement('canvas');c.width=c.height=128;const g=c.getContext('2d'),r=g.createRadialGradient(64,64,0,64,64,64);
    r.addColorStop(0,'rgba(255,255,255,.9)');r.addColorStop(.35,'rgba(255,255,255,.28)');r.addColorStop(1,'rgba(255,255,255,0)');g.fillStyle=r;g.fillRect(0,0,128,128);return new THREE.CanvasTexture(c)})();
  const calm=new THREE.Color(0x5b7be0),bad=new THREE.Color(0xff3d84),dim=new THREE.Color(0x4a60a8),mix=new THREE.Color();
  const ball=new THREE.SphereGeometry(.3,32,24),nodes={};
  for(const name in PLACES){
    const mesh=new THREE.Mesh(ball,new THREE.MeshStandardMaterial({roughness:.35,metalness:.1}));
    const halo=new THREE.Sprite(new THREE.SpriteMaterial({map:glow,transparent:true,depthWrite:false,blending:THREE.AdditiveBlending}));
    const ring=new THREE.Mesh(new THREE.TorusGeometry(.52,.035,10,56),new THREE.MeshBasicMaterial({color:0xffffff,transparent:true,opacity:0}));
    const wave=new THREE.Mesh(new THREE.TorusGeometry(.42,.02,8,56),new THREE.MeshBasicMaterial({color:0xb9c8ff,transparent:true,opacity:0,depthWrite:false}));
    const group=new THREE.Group();group.add(mesh,halo,ring,wave);world.add(group);
    const tag=document.createElement('span');tag.textContent=name;if(UNSEEN.has(name))tag.className='out';labels.append(tag);
    nodes[name]={group,mesh,halo,ring,wave,tag,heat:0,shown:0,pulse:0,gone:false};
  }
  const lineAt=new Float32Array(CALLS.length*6),lineColor=new Float32Array(CALLS.length*6);
  const lineGeo=new THREE.BufferGeometry();lineGeo.setAttribute('position',new THREE.BufferAttribute(lineAt,3));lineGeo.setAttribute('color',new THREE.BufferAttribute(lineColor,3));
  world.add(new THREE.LineSegments(lineGeo,new THREE.LineBasicMaterial({vertexColors:true,transparent:true,opacity:1})));
  const dotAt=new Float32Array(CALLS.length*DOTS*3),dotColor=new Float32Array(CALLS.length*DOTS*3);
  const dotGeo=new THREE.BufferGeometry();dotGeo.setAttribute('position',new THREE.BufferAttribute(dotAt,3));dotGeo.setAttribute('color',new THREE.BufferAttribute(dotColor,3));
  world.add(new THREE.Points(dotGeo,new THREE.PointsMaterial({size:.42,map:glow,vertexColors:true,transparent:true,depthWrite:false,blending:THREE.AdditiveBlending})));

  let turn=0,tilt=.12,drag=null,seen=true,time=0,last=0,looking=null,causes=[],wide=1,high=1;
  const at=new THREE.Vector3();
  function size(){
    const w=box.clientWidth,h=box.clientHeight;if(!w||!h)return;
    wide=w;high=h;renderer.setSize(w,h,false);camera.aspect=w/h;
    const tall=1.32,reach=Math.min(5.2,Math.max(2.3,w/h*3.9));
    for(const name in PLACES){const[x,y,z]=PLACES[name];nodes[name].group.position.set(x*reach,(2.5-y)*tall,z*1.5)}
    camera.position.set(0,.2,Math.max(15.5,(reach+1.1)/Math.tan(16*Math.PI/180)/camera.aspect));camera.lookAt(0,-.05,0);camera.updateProjectionMatrix();
    CALLS.forEach(([a,b],i)=>{nodes[a].group.position.toArray(lineAt,i*6);nodes[b].group.position.toArray(lineAt,i*6+3)});lineGeo.attributes.position.needsUpdate=true;
  }
  function paint(dt){
    for(const name in nodes){
      const n=nodes[name],cause=causes.includes(name),look=looking===name;
      n.shown+=(n.heat-n.shown)*Math.min(1,dt*7);n.pulse=Math.max(0,n.pulse-dt*.9);
      mix.copy(n.gone||UNSEEN.has(name)?dim:calm).lerp(bad,Math.min(1,n.shown*1.5));
      n.mesh.material.color.copy(mix);n.mesh.material.emissive.copy(mix).multiplyScalar(.18+n.shown*.4);n.mesh.material.wireframe=n.gone;
      const beat=still?0:Math.sin(time*5)*.05*Math.min(1,n.shown*2);
      n.mesh.scale.setScalar((UNSEEN.has(name)?.72:1)+n.shown*.45+beat);
      n.halo.material.color.copy(mix);n.halo.material.opacity=.32+n.shown*.65;n.halo.scale.setScalar(1.5+n.shown*2.2);
      n.ring.material.color.set(cause?0xff5c98:0xffffff);n.ring.material.opacity+=((cause||look?1:0)-n.ring.material.opacity)*Math.min(1,dt*8);
      n.ring.scale.setScalar((cause?1.25:1)+(still?0:Math.sin(time*3)*.05));n.ring.quaternion.copy(world.quaternion).invert();
      n.wave.material.opacity=n.pulse*.9;n.wave.scale.setScalar(1+(1-n.pulse)*2.2);n.wave.quaternion.copy(n.ring.quaternion);
      n.tag.classList.toggle('hot',n.shown>.15);n.tag.classList.toggle('look',look||cause);
    }
    CALLS.forEach(([a,b],i)=>{
      const trouble=Math.min(nodes[a].shown,Math.max(nodes[b].shown,UNSEEN.has(b)?nodes[a].shown:0));
      mix.copy(dim).lerp(bad,Math.min(1,trouble*1.8));mix.toArray(lineColor,i*6);mix.toArray(lineColor,i*6+3);
      const from=nodes[a].group.position,to=nodes[b].group.position;
      for(let j=0;j<DOTS;j++){
        const k=i*DOTS+j,p=(j/DOTS+time*(.16+(i%4)*.02))%1;
        at.lerpVectors(from,to,p).toArray(dotAt,k*3);
        const failed=trouble>.04&&j/DOTS<Math.min(1,trouble*1.4);mix.set(failed?0xff5c98:0xa9bcff).toArray(dotColor,k*3);
      }
    });
    lineGeo.attributes.color.needsUpdate=dotGeo.attributes.position.needsUpdate=dotGeo.attributes.color.needsUpdate=true;
    world.rotation.set(tilt,turn+(still||drag?0:Math.sin(time*.35)*.16),0);world.updateMatrixWorld();
    for(const name in nodes){
      at.setFromMatrixPosition(nodes[name].group.matrixWorld).project(camera);
      nodes[name].tag.style.transform=`translate(${((at.x+1)/2*wide).toFixed(1)}px,${((1-at.y)/2*high+13+high*.012).toFixed(1)}px) translateX(-50%)`;
    }
    renderer.render(scene,camera);
  }
  function frame(now){
    requestAnimationFrame(frame);
    if(!seen||document.hidden){last=now;return}
    const dt=Math.min(.05,(now-last)/1000);last=now;if(!still)time+=dt;
    paint(dt);
  }
  box.addEventListener('pointerdown',e=>{drag=[e.clientX,turn]});
  addEventListener('pointermove',e=>{if(drag)turn=Math.max(-.9,Math.min(.9,drag[1]+(e.clientX-drag[0])/260))});
  for(const x of['pointerup','pointercancel'])addEventListener(x,()=>{drag=null});
  const watch=new IntersectionObserver(es=>{seen=es[0].isIntersecting});watch.observe(box);
  const fit=new ResizeObserver(size);fit.observe(box);size();requestAnimationFrame(frame);

  return{
    show(heat,minute){
      for(const name in nodes){
        const values=heat[name];if(!values)continue;
        const i=Math.min(59,Math.floor(minute/2)),value=values[i];
        nodes[name].gone=value==null;nodes[name].heat=value||0;
        nodes[name].tag.textContent=value==null?name+' (no data)':name;
      }
      // An outside company has no metrics, so it only ever shows as the thing being called.
    },
    release(name){if(nodes[name])nodes[name].pulse=1},
    look(name){looking=nodes[name]?name:null},
    cause(names){causes=names.filter(n=>nodes[n])},
  };
};
}
