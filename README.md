# AutoCAD Ürün Kataloğu

> 🇹🇷 **Türkçe sürüm:** Bu projenin Türkçe belgeli hâli [Releases → Türkçe sürüm](https://github.com/VMG-Emjan/cad-urun-katalogu/releases/tag/turkce) altında. *(A Turkish-language edition is available under Releases.)*

A local web application that finds technical drawings (DWG) of roof / facade products through a question-and-answer wizard and transfers them to AutoCAD.

## What it does

- **Drawing processing** (`cizim_isle.py`): Converts the DWGs in the technical drawing folder to DXF on a temporary copy using the AutoCAD console (accoreconsole),
  reads text and dimensions, and generates PNG / SVG previews. It does not write to the original files.
- **Format conversion** (`cizim_cevir.py`): Converts manufacturer drawings to the company drawing format (layer, color, lineweight); it does not touch the geometry.
- **Section extraction from PDF** (`pdf_cikar.py`, `pdf_panel.py`, `pdf_zincir.py`, `pdf_detay.py`, `pdf_aksesuar.py`): For products without a drawing,
  extracts the section from the vectors in the manufacturer's catalog PDF, scales it using the dimension line and checks it against known values.
- **Wizard** (`motor.py`, `tanimlar.py`, `katalog_kur.py`): Finds the right drawing via category › subcategory › brand › product › type › thickness questions.
- **Template generation** (`sablon.py`, `pano.py`): For the selected panel / trapezoidal sheet, generates a dimensioned DWG template or an opening deduction (hatched area) and
  puts it on the Windows clipboard; it is pasted into AutoCAD with Ctrl+V.
- **Server + UI** (`sunucu.py`, `arayuz/`): A screen that runs locally only, at `http://127.0.0.1:8797`.
- `_calisma/`: tests (`motor_testi.py`, `sablon_testi.py`, `olcu_testi.py`), packaging and package testing.

## Running

```
python -X utf8 cizim_isle.py        # process drawings
python -X utf8 katalog_kur.py       # uretilen/katalog.json
python -X utf8 sunucu.py --ac       # or baslat.bat
```

`ayar.json`: `cizim_kok` (drawing folder), `accoreconsole` (AutoCAD console), `tedarikci_pdf` (manufacturer catalog PDF).

## About the data

This repository contains **code only**.

- Technical drawings (DWG), the manufacturer catalog PDF, the company drawing format and internal decision / question notes are not in the repository.
- The 182 drawing previews (SVG) under `onizleme/` have been **deleted** because they were outputs generated from real drawings;
  they are regenerated from your own drawings when `cizim_isle.py` and `cizim_cevir.py` are run.
- The drawing inventory and catalog data are not in the repository; the application must be run with your own drawings.
- Product / type codes, product page names and site addresses have been replaced with generic examples (e.g. PNL-C1005, TRC-90, LMB-102). Dimension values
  are typical market dimensions; the PDF coordinate tables in `pdf_*.py` are small fictitious samples, not taken from a real catalog.
- Brand names in the code have been anonymized as "Tedarikçi A", "Tedarikçi B" … (Supplier A, Supplier B …); drawing file paths are examples accordingly.

## Requirements

Windows, AutoCAD (accoreconsole), Python 3.11+, `ezdxf`, `pymupdf`, `pillow`.
