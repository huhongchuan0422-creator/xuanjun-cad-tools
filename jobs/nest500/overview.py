from PIL import Image,ImageDraw,ImageFont
im=Image.new('RGB',(1600,2310),'#edf2f7')
dr=ImageDraw.Draw(im)
def txt(x,y,text,size,color='#173752'):
    dr.text((x,y),text,font=ImageFont.truetype('/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc',size,index=2),fill=color)
txt(34,14,'线割板排版   /   R3 评审稿',40)
txt(36,80,'500 × 400 mm     107 个图号     170 件     25 组      蓝色为零件外轮廓，浅绿色为整宽余料区',23)
txt(36,120,'按投影视图估厚，余料区已扣上边距，未计割缝与夹持损耗。加工前须核实板厚和工艺。',20,'#8a462d')
for i,b in enumerate(boards):
    x=25+312*(i%5);y=181+424*(i//5)
    dr.rounded_rectangle((x,y,x+300,y+412),10,fill='white')
    grade={'GI':'镀锌板','C45':'45号钢','CuCrZr':'铬锆铜','40Cr':'40Cr'}[b['grade']]
    txt(x+12,y+7,f"{i+1:02d}   {grade}   {b['thickness']:g} mm   {b['pieces']}件",18)
    X=x+22;Y=y+362;f=.64
    dr.rectangle((X,Y-320,X+256,Y),fill='#fafbfc',outline='#778ea3')
    dr.rectangle((X+1,Y-319,X+255,Y-b['after']*f),fill='#d8f0e4')
    for uid,shape,j in targets:
        if j==i:
            dr.polygon([(X+(u-b['x'])*f,Y-(v-b['y'])*f) for u,v in shape.exterior.coords],fill='#5895d9',outline='#133c6a')
    txt(x+18,y+374,f"占高 {b['before']-b['margin']:.1f} → {b['after']-b['margin']:.1f} mm",18)
im.save(out/'R3-overview.png')

