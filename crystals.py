# Copyright (c) 2026 fi5so
# This Source Code Form is subject to the terms of the Mozilla Public License, v. 2.0.
# If a copy of the MPL was not distributed with this file, You can obtain one at https://mozilla.org/MPL/2.0/.
'''Счётчик кристаллов: читает «14/60» внизу консоли храма и «Energised Beacons: 14/60» в табличке маяка на карте.'''
import base64, re, zlib

from PIL import Image

# цифры и дробь из консоли храма при высоте экрана 1440, оттенки серого, 24 точки в высоту
HIGH, STEP = 24, 11
_raw = zlib.decompress(base64.b85decode(
    r'''c-oDYYjYb#8ikiw8qKuk($n43_Zdkhu(efNR8d6%HX$355WpAV7#5b;xe!bevxx(?$<4OxB(`HqGcCzv*}uE5sr>=W7tKXeHGTTL=Q#~8sQZ2cHQ?|Y^@bNT8%-26gE;U455)~Q4NwCAKq!op$cw@l1tE$r-??`IM<GpuFnr{O<?ulov$TP?jxW%gBlj(55t?@oS(I*7TP)4!#_?y8$_wr{En>PqmOSBN+@BGcR;4zKh-c$P$yin8nhLo$oDn2-P8Uq^ZMR?qsmgAfD6unqlV^N)yi!P^#?Nyr(_7UG&BXP=4be8K9*j1MOM~s)7@hLZUsS{XI@4Bjrf9x6^A9dFHJve@8JVYyPTFM!PqdMeWg`DoaVd1JcqUA-FBqrNNRqLvGg296x}~v{s<YyQIzhAMH@py(tNXPOWQsi0h~PdPaSefxvEOJ0DD~sePa*`mHPRR@f9fYq7S)sZgI|u^PLog?;)~nE<9^vAIAKXRwYem&R(m+jGK?A4a<SS<rOIf+nH4jG-BbvP@#&{5oNULr;e>E*@|kj%DJ4^uNnLc^R+bxhiSs<4AMJ+uBrHlwoiDguV{I;|VC{UazfGjIn(%Z|ER6SX+gMnqEYz%fA(Y7lleDcg>{mxlG0vsRWlFWSH#rkb87nB4tqsWq*SX~I9WBr;V^T|+WxPECU70F$3c9sde7{)-pZTZ}_>G2#>dgq%{fRI@pd<=#(1<`XIE%bAY{V0&8Aiwt<Hgl`-^F1V$Jm>GKHTnAN6TqSe7Z8cP4Q3V0H+u?_-ab<rQv9f!7riKP%;?Li>!%NCK$Oq?rTL!nsQ^(HFsA@fw6%l@Z$s8Qi7&T7G`~PiP<7cGb!_%!)1kwP9~XApS@a=8L>IoS6u2ZYYv{t4Z|~|NB37(@Bgr=v=BcI++b8yC%;Iou*o`Ba++EFA*Cvl)_@Y$UI#ZxX_era&L44*RB0u|scso%;C%(=l<iSQ2@|je#dUk7QAZPXuO5dD6d>f)yk-C{@?sRB+8GedOG0?Y{L^#fi&}yL8u@;>_|x5GctlAOpqGQ~-Kzf$AuI}3t2-=QaYq>wq!IrZ#bnx*7X|Ec3TsUMIoxMLrGyiar7w;@Q7r)$ONx(sFV9h#78piQUp*X*mI|XOrKDAmhkdu8Ezy|fEg_HGTC1g~VzR~6{-CGxHsQ1lhTL`c&K6)xu(JNNI=KvUsxxv{p5HlHwc;#zhs@m{RLhFzQ&Qb?`@L%!BlfNDq!O9YCc{da#|Ew}IGScA-`89+U5J!sY;tUbrnaLZZba)2WZMKnwZO0WDD=+MYpBu0anx)i{u?Op{V4Rpw3#$PHxLmV<-;W;U=oE_?oOo%h#0Ui`uwo!rjcS0gP3g%$6qimA{-L@{mbXo3==%TQGEXQOOJ<NGOn`JW>0=ecE|G&9#q7O)l}LW&B6tv>CtLSJR5bD%5i$LGI_e|<_c?4ez0M3wo}a(x;VE~^>+`R9-s8~dc|9}p6xt+(kq8AHb2)^N_y7XCsntQ9g8zj2;Tc`hIOPSlv^!(<yEadVH}c8^PQ6=Ypz>mn9(g7YTntfLJ8BB85PDJ=uA@G;wkLl<k)gU?WBx_lARxs2Zs+X^TIIn&(!Ln??do6eN^+p+Nlgp7)=iB_zOls94286?$pvRy0i0hv+pwk6Me_QF)lAt9!AmjPIsnz<%?Kw;)UC*1k6o9Du(IyeTX=I8pt?H51*~fWg4diXIMUZ;f|`GQ)ya|z*6vkyZ#faBw>scIk|IEO&6BIOqn)2S60hy4H-^~LbBi83ao@Nm?f$DgKjG?!i>Bv^^M`NwmH{=<?`Z@`&!#VbIcajTzN|pJ1zK?!-E&s1SUoM21FexbQ^+}7aR7}Zyf=?HTM601Kk)q)lL7Q8`rXZ$MaB72Yq56a1hr2;x%Igx`EH437~`j-a>ae2nm`<&cu78QNLV^<EGaL_uM9q&ut=s5qjvJoMHeoo_ft!C)0tT5#(x&Zk+64!eA^<(`>zZAg|xM`w^rF!8>km@7bYq*CdS6-pOiC_<C7#8{_@sHHhL5Ub_WIuRXUqnaKQT{6)dC-tgywbK5Hy3QK;jo)!?2{gG`8dZ{|G((>_^ZA&7y-4nq#4?ivPHsi_ON#7k_2HE}ysf&vjQ%&@R0`^B*$s{(d8{A0Tu{w)^LYse5H$U_nLEzQuUZd%siJ6B&e`3P(12A5IV%$6x)%Wom8Hyq>rynF|kpI>E{QT_f{QTVew1&4UXd&*nJXwv%8S~(9XJ_}>e_u_bG$vuFaQL-bXHk<VrCT9=diYh!fF_txd9J^wHH+e+5Q6?RyeTb7ny~dkRxi`GC0VB0!d^dK<1%L%H7#B2mz>D6F<kK0Y`H;by8u%f_SX9NGw`DX@>qWU<u<3HEg?EBe)ykn!SOBVF~pdIo(4L$^?Ni`H;-<o0C1~rFw8|JTMPuVo0Mi;@*IZIbY23pD9bdEShXBYW5_|vEwhu~pYpT@4FtLx@&KVh90hgHYxv0XW6%GjJNF>~0~%d;>E&o|zkC>kK#usJ{Gf>*l}mAy*1N8UlQ1mrC21VqcKal3CZq2ul)VdXv`&*-uL#4qsUB3LUzhf;C`H0V^UZ4H=BSbsW11}=_FZ)ySjS`Y;9&alaRt+uVK(Rf)xu=I98SU5Z&bF$B;P-|4MnO~ww2=IdHJKt$g|OTC7C#IAK8q2T|WQVOg|nz0OQ2PO1~^!|8{YT2%Z&JyH^-#>kkNr#ITBRV8{&y6-OB*0j{le00LJ^0m*=;47wFeF^r39j~Pi%dCF9F%2OYR0QnX|uZ?RH-Wixp48Zi`Q-mVafY<|WA~0D4g&27#!ik5P@wK1sOcN9{$hS{k?d|m4GA0~@qT2*tc2zgyB3OQXEk^q1*PGa~c>idjAneAV&uz$Gl?xeS3nO<PQtWm4rOdSLyRPMUx4dsT(WUF^NURPAU2MM|xz7x=t4-(1gZpk+<Uk2^dEwJy(H-hZ040X}<Lkr6w&0Y>Hn;MioGBpS&c$bo^n2ISa*~tnwJ+zNx$;A9Kb&M2_gv*RVkmgG0Sc^uSU7!k{ZGy*q<$j-pFu;5BZd%ZgouQsxwO_~O&ro-I1E}4UVLh}i=k9fF<-6W4(y4!Q+-3;;X<TaZi>GnwHAZt3cuS?((Z5OV){)}%)VZ-`s2SEd)G~=bmnii*y(o+U3@z)+~c-oxBlL~Qm(vh`Qlr}595zJLcVK@UmesiC|9k+Eoz~4>T~WspjMgI_0d(MVMAJ*gGmZC1De8quB<Vzs;6zHw1tK+pL3(k{{TqBMXL'''))
_WIDE = {c: 9 if c == '/' else 13 for c in '0123456789/'}
GLYPHS, _at = {}, 0
for _c, _w in _WIDE.items():
    GLYPHS[_c] = _raw[_at:_at + _w * HIGH]
    _at += _w * HIGH


def _norm(values):
    mean = sum(values) / len(values)
    size = sum((v - mean) ** 2 for v in values) ** .5
    return [(v - mean) / size for v in values] if size > 1 else None


SHAPES = {c: _norm(g) for c, g in GLYPHS.items()}


def _alike(data, width, x, y, char):
    w = _WIDE[char]
    if x < 0 or y < 0 or x + w > width or (y + HIGH) * width > len(data):
        return 0
    piece = _norm([v for j in range(y, y + HIGH) for v in data[j * width + x:j * width + x + w]])
    return sum(a * b for a, b in zip(piece, SHAPES[char])) if piece else 0


def _digit(data, width, x, y):
    return max((_alike(data, width, x + i, y + j, c), c) for c in '0123456789' for i in (-1, 0, 1) for j in (-1, 0, 1))


def read(strip, sure=.8, tip=False):
    '''Число и предел из серой полоски, приведённой к высоте экрана 1440, или None.
    В табличке маяка (tip) предел может закрыть полоска здоровья: тогда он None.'''
    data, width, high = strip.tobytes(), *strip.size
    spots = sorted(((_alike(data, width, x, y, '/'), x, y) for y in range(high - HIGH + 1) for x in range(width - 8)), reverse=True)[:12]
    best = None
    for score, x, y in spots:
        if score < sure:
            break
        left, right, marks = '', '', [score]
        for n in (1, 2):  # слева от дроби одна или две цифры
            mark, c = _digit(data, width, x + 1 - STEP * n, y)
            if mark < sure:
                break
            left, marks = c + left, marks + [mark]
        for n in (0, 1):
            mark, c = _digit(data, width, x + 8 + STEP * n, y)
            if mark < sure:
                break
            right, marks = right + c, marks + [mark]
        if tip and left and len(right) < 2:
            # строка стоит по центру: по месту дроби видно, одна цифра слева или две
            if len(left) == (2 if x * BIGGER > 32 else 1) and int(left) <= 60:
                best = max(best or (0,), (min(marks), int(left), None))
        elif left and right and int(right) % 6 == 0 and 0 <= int(left) <= int(right) <= 60 and int(right):
            found = (min(marks), int(left), int(right))
            best = max(best or found, found)
    return best and (best[1], best[2])


# Табличка маяка всплывает где угодно и на долю секунды. Ищем её заголовок «Vaal Beacon»: он на непрозрачной плашке,
# и строка точек через перекладины букв A в нём всегда одна и та же: светлое, тёмное, светлое…
TITLE = re.compile(b''.join(b'%s{%d,%d}' % (b'\xff' if n % 2 == 0 else b'\0', max(1, v - d), v + d) for n, (v, d) in enumerate(
    ((9, 2), (4, 2), (9, 2), (5, 2), (2, 1), (16, 2), (2, 1), (5, 2), (3, 1), (3, 1), (3, 1), (8, 2), (9, 2), (3, 1), (3, 1), (11, 2), (3, 1), (7, 2), (3, 1)))))
LIGHT = 144     # яркость цифр в консоли на экране, где собраны образцы
BIGGER = 1.08   # буквы в табличке крупнее, чем в консоли


def light(strip):
    '''Яркость экрана по числу в консоли: 1 как на экране, где собраны образцы. У разных людей картинка темнее или светлее.'''
    bright = sorted(strip.tobytes())[-len(strip.tobytes()) // 20:]
    return round(min(1.6, max(.3, sum(bright) / len(bright) / LIGHT)), 2)


def beacon(image, light=1, step=2):
    """Число из таблички маяка на снимке игры: (сколько, предел) или None. Снимок приведён к высоте экрана 1440.
    step: через сколько строк искать; на увеличенном снимке буквы тоньше, там нужны все."""
    width, high = image.size
    rows = image.resize((width, high // step), Image.NEAREST).convert('L').point(lambda v: 255 if v > 117 * light else 0).tobytes()
    for found in TITLE.finditer(rows):
        y, x = divmod(found.start(), width)
        spot = image.crop((x + 128, y * step + 46, x + 210, y * step + 92)).convert('L')
        spot = spot.resize((round(spot.width / BIGGER), round(spot.height / BIGGER)), Image.BICUBIC)
        got = read(spot, .75, True)
        if got:
            return got
    return None
