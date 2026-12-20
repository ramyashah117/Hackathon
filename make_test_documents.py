"""
Creates SYNTHETIC sample documents (not real people) to test the OCR pipeline:
    visa.png, national_id.png, driving_license.png, work_permit.png

    python make_test_documents.py
"""
import os

from PIL import Image, ImageDraw, ImageFont


def find_font(candidates, size):
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


SANS = ["arial.ttf", "DejaVuSans.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"]
SANS_BOLD = ["arialbd.ttf", "DejaVuSans-Bold.ttf",
             "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"]
MONO = ["cour.ttf", "consola.ttf", "DejaVuSansMono.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf"]


def check_digit(field):
    total = 0
    for i, ch in enumerate(field):
        v = int(ch) if ch.isdigit() else (ord(ch) - 55 if ch.isalpha() else 0)
        total += v * [7, 3, 1][i % 3]
    return str(total % 10)


def names_field(surname, given, width):
    return (surname + "<<" + given.replace(" ", "<")).ljust(width, "<")


# ----- MRZ builders (with correct check digits) -----
def mrv_a(country, surname, given, number, nat, dob, sex, exp):
    l1 = ("V<" + country + names_field(surname, given, 39))[:44]
    l2 = (number.ljust(9, "<") + check_digit(number.ljust(9, "<")) + nat + dob
          + check_digit(dob) + sex + exp + check_digit(exp)).ljust(44, "<")
    return [l1, l2]


def td1(country, number, dob, sex, exp, nat, surname, given):
    n9 = number.ljust(9, "<")
    l1 = ("I<" + country + n9 + check_digit(n9)).ljust(30, "<")
    l2 = dob + check_digit(dob) + sex + exp + check_digit(exp) + nat
    l2 = l2.ljust(29, "<")
    composite = check_digit(l1[5:30] + l2[0:7] + l2[8:15] + l2[18:29])
    l2 += composite
    l3 = names_field(surname, given, 30)
    return [l1, l2, l3]


def new_page(w=1000, h=640, color=(246, 244, 236)):
    img = Image.new("RGB", (w, h), color)
    return img, ImageDraw.Draw(img)


def draw_mrz(d, lines, y, font, x=30):
    for i, line in enumerate(lines):
        d.text((x, y + i * 38), line, font=font, fill="black")


def make_visa(out):
    img, d = new_page(1000, 700)
    d.text((30, 25), "REPUBLIC OF UTOPIA  -  ENTRY VISA", font=find_font(SANS_BOLD, 34), fill="black")
    f = find_font(SANS, 28)
    rows = [("Visa No:", "VS4821903"), ("Visa Type:", "TOURIST"),
            ("Name:", "ANNA MARIA ERIKSSON"), ("Nationality:", "UTOPIAN"),
            ("Date of Birth:", "07/09/1990"), ("Date of Issue:", "15/03/2026"),
            ("Valid Until:", "14/03/2027"), ("No. of Entries:", "MULTIPLE"),
            ("Duration of Stay:", "90 days")]
    for i, (k, v) in enumerate(rows):
        d.text((40, 90 + i * 46), f"{k} {v}", font=f, fill="black")
    mrz = mrv_a("UTO", "ERIKSSON", "ANNA MARIA", "VS4821903", "UTO",
                "900907", "F", "270314")
    draw_mrz(d, mrz, 560, find_font(MONO, 26), x=20)
    img.save(out)
    return mrz


def make_national_id(out):
    img, d = new_page(1000, 760)
    d.text((30, 25), "REPUBLIC OF UTOPIA  -  NATIONAL IDENTITY CARD",
           font=find_font(SANS_BOLD, 30), fill="black")
    lab, val = find_font(SANS, 22), find_font(SANS_BOLD, 32)
    items = [("Surname", "RAO"), ("Given Names", "KIRAN KUMAR"),
             ("Date of Birth", "12/05/1995"), ("Sex", "M"),
             ("ID Number", "ID7392015")]
    y = 90
    for label, value in items:          # label ABOVE value
        d.text((40, y), label, font=lab, fill=(90, 90, 90))
        d.text((40, y + 26), value, font=val, fill="black")
        y += 80
    mrz = td1("UTO", "ID7392015", "950512", "M", "301231", "UTO", "RAO", "KIRAN KUMAR")
    draw_mrz(d, mrz, 560, find_font(MONO, 30), x=20)
    img.save(out)
    return mrz


def make_driving_license(out):
    img, d = new_page(1000, 620, (235, 244, 250))
    d.text((30, 25), "DRIVING LICENCE", font=find_font(SANS_BOLD, 40), fill="black")
    f = find_font(SANS, 28)
    rows = [("DL No:", "KA0520150012345"), ("Name:", "PRIYA NAIR"),
            ("Date of Birth:", "03/11/1992"), ("Date of Issue:", "20/06/2018"),
            ("Valid Until:", "19/06/2038"), ("Class of Vehicle:", "LMV, MCWG"),
            ("Address:", "14 Lake View Road, Bengaluru 560001")]
    for i, (k, v) in enumerate(rows):
        d.text((40, 100 + i * 55), f"{k} {v}", font=f, fill="black")
    img.save(out)


def make_permit(out):
    img, d = new_page(1000, 620, (240, 246, 238))
    d.text((30, 25), "WORK PERMIT", font=find_font(SANS_BOLD, 40), fill="black")
    f = find_font(SANS, 28)
    rows = [("Permit No:", "WP20263381"), ("Permit Type:", "Skilled Worker"),
            ("Name:", "LUKAS MEYER"), ("Nationality:", "German"),
            ("Date of Birth:", "28/02/1988"), ("Date of Issue:", "01/08/2026"),
            ("Date of Expiry:", "31/07/2028")]
    for i, (k, v) in enumerate(rows):
        d.text((40, 100 + i * 55), f"{k} {v}", font=f, fill="black")
    img.save(out)


if __name__ == "__main__":
    os.makedirs("samples", exist_ok=True)
    print("visa MRZ:", make_visa("samples/visa.png"))
    print("ID MRZ  :", make_national_id("samples/national_id.png"))
    make_driving_license("samples/driving_license.png")
    make_permit("samples/work_permit.png")
    print("Created 4 sample documents in the 'samples' folder.")
