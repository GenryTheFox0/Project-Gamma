"""Build ReadAwards.exe, the data preparation helper that can also write the title's award catalogue for the tests.

Run native/out/ReadAwards.exe <default.xex> <folder>/catalogue.xdbf afterwards.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from asset_tool import compile
CATALOGUE='''    if(output.filename()==L"catalogue.xdbf"){
        if(image.resources.size()!=1)return 10;
        const auto& content=image.resources.front();
        if(content.name!="534507F1" || !image.Contains(content.va,content.size) || content.size!=547622)return 11;
        blob.assign(image.Ptr(content.va),image.Ptr(content.va)+content.size);
    }
'''
if __name__=='__main__':compile('ReadAwards',CATALOGUE)
