(detail)=>{
 load('seat');select(12);let z=m.zones[idx];if(z.id!=='S13'||z.full.indexOf(1)!==14)throw Error('revision');
 let view=$('scene');view.style.cssText='position:fixed;width:1000px;height:860px;left:0;top:0;max-height:none;min-height:0';
 ren.setPixelRatio(2);phi=0;el=detail?1.28:1.44;zoom=detail?4.3:1.09;
 if(detail)offset.fromArray(z.center).add(new THREE.Vector3(13,13,0));
 ring.visible=false;$('gun').checked=detail;move(0);
 let a=document.createElement('canvas');a.width=2160;a.height=2840;let c=a.getContext('2d');c.scale(2,2);
 let ink='#102f50',blue='#075cba',red='#d62030';
 function box(x,y,w,h,col){c.fillStyle=col;c.fillRect(x,y,w,h)}
 function txt(x,y,s,n=36,col=ink){c.fillStyle=col;c.font='bold '+n+'px "Noto Sans CJK SC",sans-serif';if(c.measureText(s).width>1040-x)throw Error('too wide '+s);c.fillText(s,x,y)}
 box(0,0,1080,1420,'white');box(0,0,1080,12,blue);
 txt(48,77,'座框分总成     /     R02b     /     '+(detail?'02   局部':'01   全景'),32,blue);
 txt(48,157,detail?'S13   这里要焊吗？':'请看红圈里的 S13',60);
 box(40,201,1000,860,'#eff5fb');c.drawImage(ren.domElement,40,201,1000,860);
 function proj(v){v.project(cam);return [540+500*v.x,631-430*v.y]}
 let V=THREE.Vector3,[x,y]=proj(new V(...z.center)),[u,v]=proj(new V(...z.center).add(new V(...z.axis)));
 if(x<85||x>985||y<245||y>1010)throw Error('crop');
 let theta=Math.atan2(v-y,u-x),r=detail?83:45;
 function arrow(x1,y1,x2,y2,color){let t=Math.atan2(y2-y1,x2-x1);c.save();c.translate(x2,y2);c.rotate(t);let d=Math.hypot(x2-x1,y2-y1);for(let s of [5,0]){c.fillStyle=s?'white':color;c.beginPath();c.moveTo(s,0);c.lineTo(-34-s,-21-s);c.lineTo(-34-s,-7-s);c.lineTo(-d,-7-s);c.lineTo(-d,7+s);c.lineTo(-34-s,7+s);c.lineTo(-34-s,21+s);c.closePath();c.fill()}c.restore()}
 for(let w of [15,9]){c.strokeStyle=w===15?'white':red;c.lineWidth=w;c.beginPath();c.arc(x,y,r,0,7);c.stroke()}
 if(detail){
 let dx=Math.cos(theta),dy=Math.sin(theta);arrow(x+110*dx,y+110*dy,x+390*dx,y+390*dy,red);
 box(678,232,335,72,'white');txt(699,282,'模拟退枪方向',41,red);
 }else{arrow(x+213,y-183,x+38,y-34,red);box(x+168,y-259,165,70,red);txt(x+205,y-208,'S13',44,'white')}
 txt(48,1144,detail?'若要焊，请在图上画出实际退枪方向。':'红圈是待确认的位置，下一张看放大图。',44);
 txt(48,1222,detail?'红箭头仅表示电脑试摆的方向。':'S13 是评审编号，图中隐藏了焊枪。',37,blue);
 txt(48,1290,detail?'模拟退到 14 mm 时，枪体与产品开始相交。':'只需确认这一处，无需修改原图。',37);
 box(40,1330,1000,2,'#bed0e2');txt(48,1385,'仅供沟通   /   未经 UG 全程验证   /   不可用于加工或操作',29,'#805027');
 return [a.toDataURL('image/jpeg',.96).split(',')[1],(()=>{let p=document.createElement('canvas');p.width=540;p.height=710;p.getContext('2d').drawImage(a,0,0,540,710);return p.toDataURL('image/jpeg',.9).split(',')[1]})()]
}
