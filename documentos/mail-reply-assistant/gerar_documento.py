"""Gera PDF A4 vetorial e copias de texto a partir de conteudo.json.

Dependencia de geracao: reportlab. Nao importa nem executa a automacao.
As fontes Vera acompanham o ReportLab, sem caminhos de uma maquina.
"""
from __future__ import annotations

import argparse
import json
import math
from pathlib import Path
from xml.sax.saxutils import escape

import reportlab
from reportlab.lib.colors import HexColor
from reportlab.lib.enums import TA_LEFT, TA_CENTER
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen import canvas
from reportlab.platypus import Paragraph

ROOT = Path(__file__).resolve().parent
# A fonte vive em documentos/ e a saida em entregas/, que o .gitignore exclui.
# Sao pastas irmas com o mesmo nome de projeto, pelo mesmo motivo que lojas/ e
# estado/: uma e escrita por pessoas e vai para o git, a outra e escrita pela
# maquina e nunca la deve chegar. Antes desta linha o destino por omissao era a
# pasta do proprio script, e com a fonte versionada isso passava a escrever
# PDFs para dentro do repositorio.
ENTREGAS = ROOT.parent.parent / 'entregas' / ROOT.name
STEM = 'Mail Reply Assistant - Funcionamento e custos'
W, H = A4
M = 42
CW = W - 2 * M
INK = '#19212D'
MUTED = '#505B69'
BLUE = '#214FA0'
PALE = '#EDF3FC'
BG = '#F5F6F8'
LINE = '#D9DFE7'
WHITE = '#FFFFFF'


def fonts():
    folder = Path(reportlab.__file__).parent / 'fonts'
    pdfmetrics.registerFont(TTFont('Vera', str(folder / 'Vera.ttf')))
    pdfmetrics.registerFont(TTFont('Vera-Bold', str(folder / 'VeraBd.ttf')))
    pdfmetrics.registerFontFamily('Vera', normal='Vera', bold='Vera-Bold')


class Layout:
    def __init__(self, path: Path):
        self.c = canvas.Canvas(str(path), pagesize=A4, pageCompression=1, invariant=1)
        self.c.setTitle(STEM)
        self.c.setAuthor('Mail Reply Assistant')
        self.c.setSubject('Funcionamento, implementacao, consumo de API e avaliacao do retorno')
        self.c.setCreator('Gerador do documento Mail Reply Assistant')
        self.c.setViewerPreference('DisplayDocTitle', 'true')
        self.page = 0
        self.text_boxes = []

    def box(self, x, y, w, h, fill=BG, border=None, radius=7):
        if x < M - .1 or x + w > W - M + .1 or y < 25 or y + h > H - 44:
            raise ValueError(f'Caixa fora das margens: {self.page} {x,y,w,h}')
        self.c.setFillColor(HexColor(fill))
        self.c.setStrokeColor(HexColor(border or fill))
        self.c.setLineWidth(.65)
        self.c.roundRect(x, H-y-h, w, h, radius, stroke=bool(border), fill=1)

    def text(self, value, x, y, w, size=10.6, leading=14.2, bold=False,
             color=INK, align=TA_LEFT, max_h=None, role='body'):
        style = ParagraphStyle('p', fontName='Vera-Bold' if bold else 'Vera',
                               fontSize=size, leading=leading, textColor=HexColor(color),
                               alignment=align, splitLongWords=True, spaceAfter=0)
        paragraph = Paragraph(escape(str(value)).replace('\n', '<br/>'), style)
        _, height = paragraph.wrap(w, H)
        if max_h is not None and height > max_h + .1:
            raise ValueError(f'Texto excede a caixa ({height:.1f}>{max_h}): {str(value)[:65]}')
        if x < M - .2 or x + w > W - M + .2 or y < 24 or y + height > H-24:
            raise ValueError(f'Texto fora das margens: {self.page} {str(value)[:65]}')
        paragraph.drawOn(self.c, x, H-y-height)
        self.text_boxes.append(dict(page=self.page, role=role, text=str(value),
                                    x=x, y=y, w=w, h=height, size=size))
        return y + height

    def line(self, x1, y1, x2, y2, color=LINE, width=.8):
        self.c.setStrokeColor(HexColor(color))
        self.c.setLineWidth(width)
        self.c.line(x1, H-y1, x2, H-y2)

    def arrow(self, x1, y1, x2, y2, color=BLUE, head=4):
        self.line(x1,y1,x2,y2,color,1.1)
        angle = math.atan2(y2-y1,x2-x1)
        for sign in (-1,1):
            self.line(x2,y2,x2-head*math.cos(angle+sign*.55),
                      y2-head*math.sin(angle+sign*.55),color,1.1)

    def icon(self, name, x, y, size=22, color=BLUE):
        c=self.c
        c.saveState()
        c.translate(x, H-y-size)
        c.scale(size/24,size/24)
        c.setStrokeColor(HexColor(color))
        c.setLineWidth(1.55)
        c.setLineCap(1)
        c.setLineJoin(1)
        def path(points, closed=False):
            p=c.beginPath()
            p.moveTo(*points[0])
            for pair in points[1:]: p.lineTo(*pair)
            if closed: p.close()
            c.drawPath(p,stroke=1,fill=0)
        if name=='email':
            c.roundRect(2.5,4.5,19,15,2,fill=0,stroke=1)
            path([(3,18),(12,11),(21,18)])
        elif name=='filtro':
            path([(2.5,20),(21.5,20),(14.5,12),(14.5,5),(9.5,3),(9.5,12)],True)
        elif name=='documentos':
            c.roundRect(3,5,14,16,1.5,stroke=1,fill=0)
            path([(18,17),(21,17),(21,2),(7,2)])
            c.line(6.5,16,13.5,16); c.line(6.5,12,13.5,12); c.line(6.5,8,11,8)
        elif name=='ia':
            c.roundRect(6,6,12,12,2,stroke=1,fill=0)
            c.rect(9.5,9.5,5,5,stroke=1,fill=0)
            for point in (8,12,16):
                c.line(point,3,point,6); c.line(point,18,point,21)
                c.line(3,point,6,point); c.line(18,point,21,point)
        elif name=='rascunho':
            path([(16,20),(4,20),(4,3),(17,3),(17,9)])
            path([(10,10),(19,19),(22,16),(13,7),(9,6)],True)
        elif name=='pessoa':
            c.circle(9,17,3.5,stroke=1,fill=0)
            p=c.beginPath();p.moveTo(2,3);p.curveTo(2,13,16,13,16,3);c.drawPath(p)
            path([(16,12),(18,10),(22,15)])
        elif name=='check':
            c.roundRect(3,3,18,18,3,stroke=1,fill=0)
            path([(7,12),(10.5,8.5),(17,16)])
        elif name=='ligacao':
            c.saveState();c.translate(12,12);c.rotate(40)
            c.roundRect(-9,-4,11,8,3.5,stroke=1,fill=0)
            c.roundRect(-2,-4,11,8,3.5,stroke=1,fill=0)
            c.restoreState()
        elif name=='config':
            for yy,xx in ((6,8),(12,16),(18,10)):
                c.line(3,yy,xx-2,yy);c.line(xx+2,yy,21,yy);c.circle(xx,yy,2,fill=0,stroke=1)
        c.restoreState()

    def heading(self, value, y, x=M, w=CW):
        return self.text(value,x,y,w,15.2,19.4,True,role='heading')

    def start(self, label, index):
        self.page=index
        self.text(label,M,31,CW-40,8.6,11.5,True,color=MUTED,role='label')
        self.line(W-M-26,36,W-M,36,BLUE,2)

    def finish(self):
        self.line(M,H-43,W-M,H-43)
        self.text('Mail Reply Assistant',M,H-35,260,8.2,10,color=MUTED,role='footer')
        self.text(f'{self.page} / 3',W-M-40,H-35,40,8.2,10,color=MUTED,
                  align=2,role='footer')
        self.c.showPage()


def page_one(l: Layout, d):
    l.start(d['label'],1)
    l.text(d['titulo'],M,62,CW,25.4,31,True,max_h=32,role='title')
    l.text(d['subtitulo'],M,105,CW,11.6,16,color=MUTED,max_h=33)
    l.box(M,145,CW,73,fill=PALE)
    l.text(d['introducao'],M+15,158,CW-30,11.2,15.3,max_h=47)

    l.heading(d['entrega_titulo'],238)
    gap=8
    card_w=(CW-4*gap)/5
    for i,item in enumerate(d['entrega']):
        x=M+i*(card_w+gap)
        l.box(x,268,card_w,117,fill=WHITE,border=LINE)
        l.icon(item['icone'],x+11,279,20)
        l.text(item['titulo'],x+11,307,card_w-22,10.3,13,True,max_h=14)
        l.text(item['texto'],x+9,329,card_w-18,10.0,12.4,max_h=49.7)

    l.text(d['integracoes_titulo'],M,396,CW,10.6,14,True)
    l.text(d['integracoes'],M,414,CW,10.25,13.8,max_h=43)
    # O detalhe contratual e a implementação ficam na página 3, junto das fases.

    l.heading(d['fluxo_titulo'],477)
    flow_y=510
    step_h=44
    for i,step in enumerate(d['fluxo']):
        y=flow_y+i*step_h
        l.icon(step['icone'],M+1,y+2,21)
        if i<5: l.arrow(M+11.5,y+26,M+11.5,y+40,color='#8A97AA',head=3)
        l.text(step['titulo'],M+35,y,205,10.8,13.7,True,max_h=14)
        l.text(step['texto'],M+35,y+16,205,10.1,12.8,max_h=26)
    right=M+268
    rw=CW-268
    l.box(right,510,rw,175,fill=BG)
    l.text(d['limites_titulo'],right+14,524,rw-28,11.5,15,True)
    yy=549
    for bullet in d['limites']:
        l.line(right+14,yy+6,right+18,yy+6,BLUE,1.4)
        end=l.text(bullet,right+25,yy,rw-39,10.1,13.5,max_h=28)
        yy=end+7
    l.text(d['dados_titulo'],right,700,rw,10.5,14,True)
    l.text(d['dados'],right,720,rw,10.0,12.6,max_h=64)
    # O ultimo no e a unica etapa responsavel pelo envio.
    l.box(M,765,244,27,fill=PALE)
    l.text(d['principio'],M+10,772,224,10.0,13.3,True,color=BLUE,max_h=14)
    l.finish()


def page_two(l: Layout,d):
    l.start(d['label'],2)
    l.text(d['titulo'],M,62,CW,25.4,31,True,max_h=32,role='title')
    l.text(d['introducao'],M,106,CW,11,15,max_h=32)
    gap=10; card_w=(CW-3*gap)/4
    for i,item in enumerate(d['custos']):
        x=M+i*(card_w+gap)
        l.box(x,150,card_w,143,fill=BG)
        l.text(item['label'],x+10,161,card_w-20,7.7,10,True,color=BLUE,max_h=21,role='label')
        l.text(item['titulo'],x+10,182,card_w-20,10.8,13.5,True,max_h=28)
        l.text(item['texto'],x+10,217,card_w-20,10.0,12.8,max_h=65)
    l.text(d['formula_label'],M,300,CW,8.4,11,True,color=MUTED,role='label')
    y=319
    widths=[121,135,124,131]
    x=M
    for i,(value,width) in enumerate(zip(d['formula'],widths)):
        l.text(value,x,y,width-16,10.2,13.2,True,color=BLUE,max_h=27)
        if i<3:l.text('+',x+width-14,y,14,12.5,14,True,color=BLUE)
        x+=width
    l.text(d['cobranca']+' '+d['medicao'],M,350,CW,9.8,13.1,color=MUTED,max_h=66)

    l.heading(d['tokens_titulo'],427)
    l.text(d['tokens_definicao'],M,454,CW,10.6,14.2,max_h=44)
    iw=196; ow=196; mid_w=54
    l.box(M,495,iw,72,fill=PALE)
    l.text(d['entrada_titulo'],M+12,508,iw-24,9.2,12,True,color=BLUE)
    l.text(d['entrada'],M+12,530,iw-24,10.2,13.6,max_h=28)
    mx=M+(CW-mid_w)/2
    l.box(mx,509,mid_w,44,fill=WHITE,border=BLUE)
    l.text(d['ia'],mx,521,mid_w,14,18,True,color=BLUE,align=TA_CENTER)
    ox=M+CW-ow
    l.arrow(M+iw+4,531,mx-5,531)
    l.arrow(mx+mid_w+5,531,ox-5,531)
    l.box(ox,495,ow,72,fill=PALE)
    l.text(d['saida_titulo'],ox+12,508,ow-24,9.2,12,True,color=BLUE)
    l.text(d['saida'],ox+12,530,ow-24,10.2,13.6,max_h=28)
    l.text(d['custo_depende'],M,580,CW,10.5,14.0,True,max_h=43)
    l.text(d['fatores_titulo'],M,621,CW,10.2,13.5,True)
    for i,value in enumerate(d['fatores']):
        col=i%3;row=i//3
        x=M+col*(CW+12)/3;y=643+row*21
        l.text('+',x,y,12,10.6,14,True,color=BLUE)
        l.text(value,x+15,y,(CW-24)/3-15,9.8,13.5,max_h=14)
    for i,note in enumerate(d['notas']):
        x=M+i*(CW+16)/3; nw=(CW-32)/3
        l.line(x,693,x+nw,693)
        l.text(note['titulo'],x,702,nw,10,13.1,True)
        l.text(note['texto'],x,723,nw,9.8,12.7,max_h=66)
    # A medicao e a faturacao sao apresentadas junto das componentes do custo.
    l.finish()


def page_three(l: Layout,p1,p2,d):
    l.start(d['label'],3)
    l.text(d['titulo'],M,62,CW,24,30,True,max_h=31,role='title')
    l.text(d['introducao'],M,106,CW,10.7,14.5,max_h=30)
    gap=20; fw=(CW-2*gap)/3
    for i,phase in enumerate(d['fases']):
        x=M+i*(fw+gap)
        l.box(x,149,fw,93,fill=PALE if i==2 else BG)
        l.text(phase['label'],x+12,160,fw-24,8.5,11,True,color=BLUE,role='label')
        l.text(phase['titulo'],x+12,181,fw-24,10.8,13.8,True,max_h=28)
        l.text(phase['texto'],x+12,215,fw-24,9.5,12.0,max_h=25)
        if i<2:l.arrow(x+fw+3,195,x+fw+gap-3,195)
    l.heading(d['trabalho_titulo'],259)
    colw=(CW-36)/4
    for i in range(4):
        x=M+i*(colw+12)
        l.line(x,289,x+colw,289)
        end=l.text(d['trabalho'][2*i],x,300,colw,10,13.4,max_h=41)
        l.text(d['trabalho'][2*i+1],x,end+7,colw,10,13.4,max_h=41)
    l.text(d['manutencao']+' '+p1['proposta'],M,377,CW,10.1,13.4,max_h=67)

    l.heading(d['retorno_titulo'],450)
    l.box(M,481,CW,145,fill=PALE)
    l.text(d['exemplo_label'],M+15,493,285,8.5,11,True,color=BLUE,role='label')
    cx=M+15
    for i,(value,unit) in enumerate(zip(d['calculo'],d['unidades'])):
        l.text(value,cx,517,51,19,23,True,color=BLUE)
        l.text(unit,cx,546,80,9.7,12.3,max_h=26)
        if i<2:l.text('×',cx+71,522,15,13,17,color=MUTED)
        cx+=91
    l.text('= '+d['minutos'],M+15,584,250,11,14.5,True)
    ox=M+323
    l.text(d['resultado'],ox,494,170,44,51,True,color=BLUE)
    l.text(d['resultado_unidade'],ox,546,170,13.5,17,True,color=BLUE)
    l.text(d['aviso'],ox,572,CW-338,9.7,12.6,max_h=39)
    l.text(d['desconta_revisao'],M+15,631,CW-30,9.4,12.5,max_h=13)
    l.text(d['comparacao_titulo'],M,652,CW,10.6,14,True)
    l.text(d['comparacao'],M,671,CW,10.5,14,color=BLUE,max_h=29)
    end=l.text(d['favoravel'],M,694,CW,10.0,13.2,max_h=41)
    l.text(d['despesas'],M,end+7,CW,9.8,12.7,max_h=27)
    l.text(d['referencia'],M,772,CW,7.8,10,color=MUTED,role='reference')
    l.text(d['url'],M,784,CW,7.8,10,color=MUTED,role='reference')
    l.c.linkURL(d['url'],(M,H-794,M+pdfmetrics.stringWidth(d['url'],'Vera',7.8),H-784),relative=0,thickness=0)
    l.finish()


def export_text(data,root):
    """Copias lineares de leitura; a composicao visual de referencia e o PDF."""
    blocks=[]
    def add(kind,value): blocks.append((kind,value.replace('\n',' ')))
    p1,p2,p3=(data[key] for key in ('pagina1','pagina2','pagina3'))
    add('title',data['produto']+' - '+data['documento'])
    add('p',p1['subtitulo'])
    add('p',p1['introducao'])
    add('heading',p1['entrega_titulo'])
    for item in p1['entrega']:
        add('bullet',item['titulo']+': '+item['texto'])
    add('heading',p1['integracoes_titulo'])
    add('p',p1['integracoes'])
    add('heading',p1['fluxo_titulo'])
    for i,item in enumerate(p1['fluxo'],1):
        add('step',f"{i}. {item['titulo']}: {item['texto']}")
    add('emphasis',p1['principio'])
    add('heading',p1['limites_titulo'])
    for value in p1['limites']:add('bullet',value)
    add('heading',p1['dados_titulo'])
    add('p',p1['dados'])

    add('heading',p2['titulo'])
    add('p',p2['introducao'])
    for item in p2['custos']:
        add('bullet',f"{item['titulo']} ({item['label'].lower()}): {item['texto']}")
    add('emphasis','Custo total = '+' + '.join(p2['formula']))
    add('p',p2['cobranca']+' '+p2['medicao'])
    add('heading',p2['tokens_titulo'])
    add('p',p2['tokens_definicao'])
    add('p',p2['entrada_titulo']+': '+p2['entrada'])
    add('p',p2['ia']+' → '+p2['saida_titulo']+': '+p2['saida'])
    add('emphasis',p2['custo_depende'])
    add('heading',p2['fatores_titulo'])
    for value in p2['fatores']:add('bullet',value)
    for item in p2['notas']:
        add('p',item['titulo']+': '+item['texto'])

    add('heading',p3['titulo'])
    add('p',p3['introducao'])
    for item in p3['fases']:
        add('bullet',f"{item['label']} - {item['titulo']}: {item['texto']}")
    add('heading',p3['trabalho_titulo'])
    for value in p3['trabalho']:add('bullet',value)
    add('p',p3['manutencao']+' '+p1['proposta'])
    add('heading',p3['retorno_titulo'])
    add('emphasis',p3['exemplo_label'])
    terms=[f'{value} {unit}' for value,unit in zip(p3['calculo'],p3['unidades'])]
    add('emphasis',' × '.join(terms)+' = '+p3['minutos']+' = '+p3['resultado']+' '+p3['resultado_unidade'])
    add('p',p3['aviso'])
    add('p',p3['desconta_revisao'])
    add('p',p3['comparacao_titulo']+': '+p3['comparacao'])
    add('p',p3['favoravel'])
    add('p',p3['despesas'])
    add('p',p3['referencia'])
    add('url',p3['url'])

    md=[]
    for kind,value in blocks:
        prefix={'title':'# ','heading':'## ','bullet':'- '}.get(kind,'')
        md.append(prefix+('**'+value+'**' if kind=='emphasis' else value)+'\n')
    (root/(STEM+'.md')).write_text('\n'.join(md),encoding='utf-8')

    def rtf_escape(value):
        result=[]
        # O RTF usa unidades UTF-16 assinadas, incluindo pares substitutos.
        raw=value.encode('utf-16-le')
        for i in range(0,len(raw),2):
            n=int.from_bytes(raw[i:i+2],'little')
            if n in (92,123,125):result.append('\\'+chr(n))
            elif n<128:result.append(chr(n))
            else:result.append('\\u'+str(n if n<32768 else n-65536)+'?')
        return ''.join(result)

    rtf=[r'{\rtf1\ansi\ansicpg1252\deff0\uc1',
         r'{\fonttbl{\f0\fswiss Arial;}}',
         r'{\colortbl;\red25\green33\blue45;\red33\green79\blue160;}',
         r'\paperw11906\paperh16838\margl840\margr840\margt840\margb840',
         r'{\info{\title '+rtf_escape(STEM)+r'}{\author Mail Reply Assistant}}',
         r'{\footer\pard\f0\fs18 Mail Reply Assistant\tab '+r'{\field{\*\fldinst PAGE}{\fldrslt 1}}\par}']
    styles={'title':r'\b\fs38\sa240\keepn ',
            'heading':r'\b\fs26\sb180\sa120\keepn ',
            'emphasis':r'\b\cf2 ',
            'bullet':r'\li240\fi-240 ',
            'step':r'\li240\fi-240 '}
    for kind,value in blocks:
        if kind=='url':
            value=rtf_escape(value)
            body=r'{\field{\*\fldinst HYPERLINK "'+value+r'"}{\fldrslt\ul\cf2 '+value+'}}'
        else:
            body=rtf_escape(('- ' if kind=='bullet' else '')+value)
        rtf.append(r'\pard\plain\f0\fs22\cf1\sa120\sl276\slmult1 '+styles.get(kind,'')+body+r'\par')
    rtf.append('}')
    (root/(STEM+'.rtf')).write_text('\n'.join(rtf),encoding='ascii')


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir',type=Path,default=ENTREGAS)
    args=parser.parse_args()
    root=args.output_dir.resolve();root.mkdir(parents=True,exist_ok=True)
    data=json.loads((ROOT/'conteudo.json').read_text(encoding='utf-8'))
    fonts()
    layout=Layout(root/(STEM+'.pdf'))
    page_one(layout,data['pagina1'])
    page_two(layout,data['pagina2'])
    page_three(layout,data['pagina1'],data['pagina2'],data['pagina3'])
    layout.c.save()
    qa=root/'.qa';qa.mkdir(exist_ok=True)
    (qa/'layout.json').write_text(json.dumps(layout.text_boxes,ensure_ascii=False,indent=2),encoding='utf-8')
    export_text(data,root)
    print(root/(STEM+'.pdf'))


if __name__=='__main__':
    main()
