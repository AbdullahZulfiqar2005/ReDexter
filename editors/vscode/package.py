"""Build the local, grammar-only extension with Python's standard library."""
import json
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

root = Path(__file__).resolve().parent
info = json.loads((root / 'package.json').read_text())
with ZipFile(root / 'rsmali.vsix', 'w', ZIP_DEFLATED) as z:
    for name in ('package.json', 'rsmali.tmLanguage.json'):
        json.loads((root / name).read_text())
        z.write(root / name, 'extension/' + name)
    z.writestr('[Content_Types].xml', """<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
    <Default Extension="json" ContentType="application/json"/>
    <Default Extension="vsixmanifest" ContentType="text/xml"/></Types>""")
    z.writestr('extension.vsixmanifest', f"""<PackageManifest Version="2.0.0" xmlns="http://schemas.microsoft.com/developer/vsx-schema/2011">
    <Metadata><Identity Language="en-US" Id="{info['name']}" Publisher="{info['publisher']}" Version="{info['version']}"/>
    <DisplayName>{info['displayName']}</DisplayName><Description>{info['description']}</Description>
    <Properties><Property Id="Microsoft.VisualStudio.Code.Engine" Value="{info['engines']['vscode']}"/></Properties></Metadata>
    <Installation><InstallationTarget Id="Microsoft.VisualStudio.Code"/></Installation>
    <Dependencies/><Assets><Asset Type="Microsoft.VisualStudio.Code.Manifest" Path="extension/package.json" Addressable="true"/></Assets>
    </PackageManifest>""")
