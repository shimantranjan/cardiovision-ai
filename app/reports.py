"""Printable research prediction reports without remote resources."""

from html import escape
import re


PNG_URL = re.compile(r"data:image/png;base64,[A-Za-z0-9+/]+={0,2}")


def _text(value: object) -> str:
    return escape(str(value))


def _figure(title: str, source: object) -> str:
    if not isinstance(source, str) or not PNG_URL.fullmatch(source):
        return ""
    return f'<figure><img alt="{title}" src="{source}"><figcaption>{title}</figcaption></figure>'


def prediction_report(prediction: dict) -> str:
    explanation = prediction.get("explanation") or {}
    images = "".join((
        _figure("Original fundus image", explanation.get("original") or prediction.get("image")),
        _figure("Grad-CAM attribution", explanation.get("heatmap")),
        _figure("Grad-CAM overlay", explanation.get("overlay")),
    ))
    model = prediction["model"]
    probabilities = prediction["probabilities"]
    quality = prediction["quality"]
    vessels = (prediction.get("vascular") or {}).get("features") or {}
    vessel_rows = "".join(f"<dt>{_text(name.replace('_', ' ').capitalize())}</dt><dd>{value:.5g}</dd>"
                          for name, value in vessels.items())
    vascular_section = f"<h2>Exploratory vascular measurements</h2><dl>{vessel_rows}</dl>" if vessel_rows else ""
    quality_warnings = ", ".join(quality.get("warnings", ())) or "None recorded"
    return f"""<!doctype html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>CardioVision AI research report</title>
<style>
body {{ font: 15px/1.5 system-ui, sans-serif; color: #142435; margin: 5vh auto; max-width: 800px; padding: 24px; }}
h1, h2 {{ line-height: 1.2; }} h2 {{ font-size: 18px; }}
dl {{ display: grid; grid-template-columns: minmax(150px, 1fr) 2fr; gap: 6px 18px; }}
dt {{ font-weight: 600; }} dd {{ margin: 0; overflow-wrap: anywhere; }}
section {{ display: flex; flex-wrap: wrap; gap: 12px; }} figure {{ margin: 0; break-inside: avoid; }}
img {{ display: block; width: min(220px, 80vw); border-radius: 5px; }}
footer {{ margin-top: 2em; border-top: 1px solid #a3b5c2; padding-top: 1em; }}
</style>
<h1>CardioVision AI research report</h1>
<p>Retinal Fundus Image Analysis for Cardiovascular Risk Research</p>
<h2>Prediction summary</h2>
<dl>
<dt>Analysis</dt><dd>{_text(prediction['id'])}</dd>
<dt>Analysis time (UTC)</dt><dd>{_text(prediction['created_at'])}</dd>
<dt>Eye</dt><dd>{_text(prediction['eye'])}</dd>
<dt>CIMT-related classification</dt><dd>{_text(prediction['prediction']['label'])}</dd>
<dt>Normal probability</dt><dd>{probabilities['normal']:.3f}</dd>
<dt>Abnormal probability</dt><dd>{probabilities['abnormal']:.3f}</dd>
<dt>Decision threshold</dt><dd>{prediction['threshold']:.3f}</dd>
<dt>Prediction entropy</dt><dd>{prediction['entropy']:.3f} bits</dd>
<dt>Model experiment</dt><dd>{_text(model['experiment_id'])}</dd>
<dt>Architecture</dt><dd>{_text(model.get('architecture', 'EfficientNet-B0'))}</dd>
<dt>Image quality flags</dt><dd>{_text(quality_warnings)}</dd>
</dl>
<section>{images}</section>
<p>{_text(explanation.get('limitations', ''))}</p>
{vascular_section}
<footer>For research use only. This analysis is a CIMT-related image classification and is unsuitable for clinical diagnosis or treatment decisions.</footer>
</html>"""
