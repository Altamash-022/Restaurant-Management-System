from flask import Blueprint, render_template, Response, url_for

public_bp = Blueprint("public", __name__)

@public_bp.route("/privacy")
def privacy():
    return render_template("legal/privacy.html")

@public_bp.route("/terms")
def terms():
    return render_template("legal/terms.html")

@public_bp.route("/robots.txt")
def robots_txt():
    lines = [
        "User-agent: *",
        "Allow: /login",
        "Allow: /privacy",
        "Allow: /terms",
        "Disallow: /admin/",
        "Disallow: /manager/",
        "Disallow: /waiter/",
        "Disallow: /kitchen/",
        "Disallow: /cashier/",
        "Disallow: /cleaner/",
        "Disallow: /t/",
        f"Sitemap: {url_for('public.sitemap_xml', _external=True)}"
    ]
    return Response("\n".join(lines), mimetype="text/plain")

@public_bp.route("/sitemap.xml")
def sitemap_xml():
    pages = [
        url_for("auth.login", _external=True),
        url_for("public.privacy", _external=True),
        url_for("public.terms", _external=True),
    ]
    xml_items = "\n".join(
        f"  <url><loc>{loc}</loc><changefreq>weekly</changefreq><priority>0.8</priority></url>"
        for loc in pages
    )
    xml = f"""<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
{xml_items}
</urlset>"""
    return Response(xml, mimetype="application/xml")