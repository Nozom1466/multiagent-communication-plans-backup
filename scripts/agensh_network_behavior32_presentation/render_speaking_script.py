"""Render the delivered deck's Chinese manuscript as an editable Word document."""
from pathlib import Path
import argparse
import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile

W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
R='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
ET.register_namespace('w',W);ET.register_namespace('r',R)
def elem(tag,attrs=None):return ET.Element('{'+W+'}'+tag,{'{'+W+'}'+k:str(v) for k,v in (attrs or {}).items()})
def sub(parent,tag,attrs=None):
    node=elem(tag,attrs);parent.append(node);return node
def xml(node):return ET.tostring(node,encoding='utf-8',xml_declaration=True)
def sha(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()

def paragraph(body,text,style='Body',pagebreak=False):
    p=sub(body,'p');props=sub(p,'pPr');sub(props,'pStyle',{'val':style})
    if pagebreak:sub(props,'pageBreakBefore')
    for i,chunk in enumerate(re.split(r'\*\*(.*?)\*\*',text)):
        if not chunk:continue
        run=sub(p,'r')
        if i%2:sub(sub(run,'rPr'),'b')
        t=sub(run,'t');t.text=chunk;t.set('{http://www.w3.org/XML/1998/namespace}space','preserve')
    return p

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--source',type=Path,required=True)
    ap.add_argument('--deck',type=Path,required=True);ap.add_argument('--out',type=Path,required=True);a=ap.parse_args()
    assert not a.out.exists();a.out.mkdir(parents=True)
    source=a.source.read_text()
    with zipfile.ZipFile(a.deck) as deck_zip:
        presentation=ET.fromstring(deck_zip.read('ppt/presentation.xml'))
    slide_count=len(presentation.findall('.//{http://schemas.openxmlformats.org/presentationml/2006/main}sldId'))
    headings=[int(n) for n in re.findall(r'^## 第 (\d+) 页',source,re.M)]
    assert slide_count>0 and headings==list(range(1,slide_count+1)), 'Manuscript sections must match the actual deck'
    font=Path('/data/group_data/cx_group/tianshim/nb32_manuscript_fonts/NB32Chinese.ttf')
    bindings={str(p.resolve()):sha(p) for p in [a.source,a.deck,Path(__file__),font,font.with_name('fonts.conf')]}
    doc=elem('document');body=sub(doc,'body');section_count=0
    for block in source.strip().split('\n\n'):
        block=block.strip()
        if not block:continue
        if block.startswith('# '):paragraph(body,block[2:],'Title')
        elif block.startswith('## '):
            paragraph(body,block[3:],'Heading',section_count>0);section_count+=1
        else:paragraph(body,block)
    sect=sub(body,'sectPr')
    footer=sub(sect,'footerReference',{'type':'default'});footer.set('{'+R+'}id','rFooter')
    sub(sect,'pgSz',{'w':11906,'h':16838})
    sub(sect,'pgMar',{'top':1134,'right':1134,'bottom':1134,'left':1134,'header':567,'footer':567,'gutter':0})
    styles=elem('styles')
    defaults=sub(styles,'docDefaults');rp=sub(sub(defaults,'rPrDefault'),'rPr')
    sub(rp,'rFonts',{'ascii':'Arial','hAnsi':'Arial','eastAsia':'NB32 Chinese','cs':'Arial'})
    sub(rp,'sz',{'val':24});sub(rp,'szCs',{'val':24});sub(rp,'lang',{'val':'en-US','eastAsia':'zh-CN'})
    for name,size,color,bold in [('Body',24,'172B42',False),('Title',36,'172B42',True),('Heading',30,'244C73',True)]:
        st=sub(styles,'style',{'type':'paragraph','styleId':name});sub(st,'name',{'val':name})
        pp=sub(st,'pPr');sub(pp,'spacing',{'after':150,'line':330,'lineRule':'auto'})
        if name!='Body':sub(pp,'keepNext')
        rp=sub(st,'rPr');sub(rp,'sz',{'val':size});sub(rp,'color',{'val':color})
        if bold:sub(rp,'b')
    footer=elem('ftr');p=sub(footer,'p');sub(sub(p,'pPr'),'jc',{'val':'center'})
    r=sub(p,'r');sub(r,'t').text='中文讲稿 · '
    field=sub(p,'fldSimple',{'instr':'PAGE'});sub(sub(field,'r'),'t').text='1'
    pkg_rel='http://schemas.openxmlformats.org/package/2006/relationships'
    rels=ET.Element('Relationships',xmlns=pkg_rel)
    ET.SubElement(rels,'Relationship',Id='rDoc',Type=R+'/officeDocument',Target='word/document.xml')
    docrels=ET.Element('Relationships',xmlns=pkg_rel)
    ET.SubElement(docrels,'Relationship',Id='rStyles',Type=R+'/styles',Target='styles.xml')
    ET.SubElement(docrels,'Relationship',Id='rFooter',Type=R+'/footer',Target='footer1.xml')
    types=ET.Element('Types',xmlns='http://schemas.openxmlformats.org/package/2006/content-types')
    ET.SubElement(types,'Default',Extension='rels',ContentType='application/vnd.openxmlformats-package.relationships+xml')
    ET.SubElement(types,'Default',Extension='xml',ContentType='application/xml')
    for part,kind in [('document','document.main'),('styles','styles'),('footer1','footer')]:
        ET.SubElement(types,'Override',PartName='/word/'+part+'.xml',ContentType='application/vnd.openxmlformats-officedocument.wordprocessingml.'+kind+'+xml')
    path=a.out/'chinese_speaking_script.docx'
    with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
        for name,node in [('[Content_Types].xml',types),('_rels/.rels',rels),('word/document.xml',doc),('word/styles.xml',styles),('word/footer1.xml',footer),('word/_rels/document.xml.rels',docrels)]:z.writestr(name,xml(node))
    assert all(sha(p)==digest for p,digest in bindings.items())
    (a.out/'manifest.json').write_text(json.dumps(dict(source_sha256=bindings,slides=slide_count,sections=section_count,deck_sha256=sha(a.deck),docx_sha256=sha(path),pdf_pending=True),indent=2)+'\n')
    print(path)

if __name__=='__main__':main()
