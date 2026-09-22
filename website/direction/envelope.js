import * as T from '../vendor/three.module.min.js';

// One procedural paper carrier. No ambient loop: draw only during entry,
// meaningful scroll extraction or resize. Budget: <1k triangles, DPR <=1.5.
export function mountEnvelope(host, figure, onFailure) {
  const renderer = new T.WebGLRenderer({ alpha: true, antialias: true, powerPreference: 'low-power' });
  renderer.setPixelRatio(Math.min(devicePixelRatio, 1.5));
  renderer.setClearColor(0, 0);
  renderer.outputColorSpace = T.SRGBColorSpace;
  renderer.toneMapping = T.ACESFilmicToneMapping;
  renderer.toneMappingExposure = .9;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = T.PCFSoftShadowMap;
  host.append(renderer.domElement);
  const scene = new T.Scene();
  const camera = new T.OrthographicCamera(-4, 4, 3, -3, .1, 40);
  camera.position.set(0, 0, 12);
  const root = new T.Group();
  root.rotation.set(-.19, -.22, -.085);
  root.position.y = -.45;
  scene.add(root);
  scene.add(new T.AmbientLight('#ffffff', 1.6));
  const key = new T.DirectionalLight('#ffffff', 2.0);
  key.position.set(-3, 5, 9);
  key.castShadow = true;
  key.shadow.mapSize.set(1024, 1024);
  key.shadow.radius = 4;
  Object.assign(key.shadow.camera, { left: -5, right: 5, top: 5, bottom: -5, near: .1, far: 20 });
  key.shadow.bias = -.001;
  key.shadow.normalBias = .03;
  scene.add(key);
  const geometries = [], materials = [], textures = [];
  const material = (color) => {
    const mat = new T.MeshStandardMaterial({ color, roughness: .94, metalness: 0 });
    materials.push(mat);
    return mat;
  };
  const body = material('#b4b7ac'), fold = material('#d0d2c7'), lower = material('#c4c7ba');
  function polygon(points, mat, z, parent = root) {
    const shape = new T.Shape();
    shape.moveTo(...points[0]);
    points.slice(1).forEach(point => shape.lineTo(...point));
    shape.closePath();
    const geometry = new T.ExtrudeGeometry(shape, { depth: .028, bevelEnabled: true, bevelThickness: .012, bevelSize: .013, bevelSegments: 2, steps: 1 });
    geometries.push(geometry);
    const mesh = new T.Mesh(geometry, mat);
    mesh.position.z = z;
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    parent.add(mesh);
    return mesh;
  }
  polygon([[-2.25, -1.4], [2.25, -1.4], [2.25, 1.2], [-2.25, 1.2]], body, -.18);
  polygon([[-2.25, 1.2], [0, 2.6], [2.25, 1.2]], fold, -.19);
  const context = new T.Group();
  context.position.set(.24, .83, -.08); context.rotation.z = .09; root.add(context);
  polygon([[-1.99, -1.62], [1.99, -1.62], [1.99, 1.62], [-1.99, 1.62]], material('#dcded2'), -.07, context);
  const letter = new T.Group();
  root.add(letter);
  polygon([[-1.98, -1.7], [1.98, -1.7], [1.98, 1.7], [-1.98, 1.7]], material('#fffdf4'), -.055, letter);
  const canvas = document.createElement('canvas');
  canvas.width = 1100; canvas.height = 950;
  const ink = canvas.getContext('2d');
  ink.fillStyle = '#fffef9'; ink.fillRect(0, 0, canvas.width, canvas.height);
  ink.fillStyle = '#62665e'; ink.font = '600 27px Manrope, Arial';
  ink.fillText('DEVOLUÇÃO / LOJA A', 82, 93);
  ink.strokeStyle = '#d9dbd0'; ink.lineWidth = 2;
  ink.beginPath(); ink.moveTo(82, 127); ink.lineTo(1018, 127); ink.stroke();
  ink.fillStyle = '#292d29'; ink.font = '600 60px Manrope, Arial';
  ink.fillText('Contexto reunido.', 82, 236);
  ink.fillText('Resposta preparada.', 82, 311);
  ink.font = '34px Manrope, Arial';
  ink.fillText('30 dias para devolver.', 82, 410);
  ink.fillText('Portes a cargo da loja.', 82, 468);
  ink.strokeStyle = '#d9dbd0'; ink.beginPath(); ink.moveTo(82, 529); ink.lineTo(1018, 529); ink.stroke();
  ink.fillStyle = '#a33e26'; ink.font = '700 26px Manrope, Arial';
  ink.fillText('POR REVER PELA EQUIPA', 82, 590);
  const texture = new T.CanvasTexture(canvas); texture.colorSpace = T.SRGBColorSpace; textures.push(texture);
  const faceMaterial = new T.MeshBasicMaterial({ map: texture, toneMapped: false }); materials.push(faceMaterial);
  const faceGeometry = new T.PlaneGeometry(3.94, 3.38); geometries.push(faceGeometry);
  const face = new T.Mesh(faceGeometry, faceMaterial); face.position.z = -.009; letter.add(face);
  polygon([[-2.25, -1.4], [.05, -.14], [-2.25, 1.2]], fold, .13);
  polygon([[2.25, -1.4], [2.25, 1.2], [-.05, -.14]], body, .14);
  polygon([[-2.25, -1.4], [2.25, -1.4], [0, -.04]], lower, .20);
  const stampCanvas = document.createElement('canvas'); stampCanvas.width = 512; stampCanvas.height = 128;
  const stampInk = stampCanvas.getContext('2d');
  stampInk.fillStyle = '#a33e26'; stampInk.fillRect(0, 0, 512, 128);
  stampInk.fillStyle = '#fffef9'; stampInk.font = '600 42px Manrope, Arial'; stampInk.fillText('POR REVER', 35, 81);
  const stampTexture = new T.CanvasTexture(stampCanvas); stampTexture.colorSpace = T.SRGBColorSpace; textures.push(stampTexture);
  const stampGeometry = new T.PlaneGeometry(1.32, .33); geometries.push(stampGeometry);
  const stampMaterial = new T.MeshBasicMaterial({ map: stampTexture, toneMapped: false }); materials.push(stampMaterial);
  const stamp = new T.Mesh(stampGeometry, stampMaterial); stamp.position.set(-1.33, -1.04, .26); root.add(stamp);
  const shadowGeometry = new T.PlaneGeometry(20, 20); geometries.push(shadowGeometry);
  const shadowMaterial = new T.ShadowMaterial({ opacity: .055 }); materials.push(shadowMaterial);
  const shadow = new T.Mesh(shadowGeometry, shadowMaterial); shadow.position.z = -.62; shadow.receiveShadow = true; scene.add(shadow);

  let disposed = false, visible = true, raf = 0, start = null, entry = 0, entryComplete = false, lastPaint = 0;
  const clamp = value => Math.max(0, Math.min(1, value));
  function draw(now) {
    raf = 0;
    if (disposed || document.hidden || !visible) return;
    if (!entryComplete && now - lastPaint < 1000 / 60) { request(); return; }
    lastPaint = now;
    if (start === null) start = now;
    entry = entryComplete ? 1 : clamp((now - start) / 1000);
    const ease = 1 - (1 - entry) ** 3;
    const bounds = figure.getBoundingClientRect();
    const scroll = clamp((innerHeight * .56 - bounds.top) / (innerHeight * .65));
    // The sheet rises to reveal preparation and stops, still in its carrier.
    letter.position.y = .45 + .31 * ease + .35 * scroll;
    context.position.x = .14 + .10 * ease + .13 * scroll;
    renderer.render(scene, camera);
    figure.dataset.renderer = 'webgl';
    figure.dataset.entry = entry < 1 ? 'preparing' : 'settled';
    figure.dataset.progress = scroll.toFixed(3);
    figure.dataset.letterY = letter.position.y.toFixed(3);
    figure.dataset.webglFrames = String(Number(figure.dataset.webglFrames || 0) + 1);
    figure.dataset.drawCalls = String(renderer.info.render.calls);
    figure.dataset.triangles = String(renderer.info.render.triangles);
    figure.dataset.dpr = String(renderer.getPixelRatio());
    if (entry < 1) request(); else entryComplete = true;
  }
  function request() { if (!raf && !disposed && visible && !document.hidden) raf = requestAnimationFrame(draw); }
  function measure() {
    const { width, height } = host.getBoundingClientRect();
    if (!width || !height) return;
    const ratio = width / height;
    camera.left = -2.65 * ratio; camera.right = 2.65 * ratio;
    camera.top = 2.65; camera.bottom = -2.65; camera.updateProjectionMatrix();
    renderer.setSize(width, height, false); request();
  }
  function visibility() {
    if (document.hidden) { cancelAnimationFrame(raf); raf = 0; }
    else { if (!entryComplete) start = null; request(); }
  }
  function lost(event) { event.preventDefault(); dispose(); onFailure(); }
  const resize = new ResizeObserver(measure); resize.observe(host);
  const intersection = new IntersectionObserver(entries => {
    visible = entries[0].isIntersecting;
    if (visible) request(); else { cancelAnimationFrame(raf); raf = 0; }
  });
  intersection.observe(figure);
  window.addEventListener('scroll', request, { passive: true });
  document.addEventListener('visibilitychange', visibility);
  renderer.domElement.addEventListener('webglcontextlost', lost);
  function dispose() {
    if (disposed) return;
    disposed = true; cancelAnimationFrame(raf); resize.disconnect(); intersection.disconnect();
    window.removeEventListener('scroll', request); document.removeEventListener('visibilitychange', visibility);
    renderer.domElement.removeEventListener('webglcontextlost', lost);
    geometries.forEach(geometry => geometry.dispose()); materials.forEach(mat => mat.dispose()); textures.forEach(tex => tex.dispose());
    key.shadow.map?.dispose();
    renderer.dispose(); renderer.domElement.remove(); figure.dataset.renderer = 'paper';
  }
  measure();
  return { dispose };
}
