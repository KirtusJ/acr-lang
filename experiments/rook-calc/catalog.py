"""Single source for the ordered form labels, help, and test routes."""
import json
from pathlib import Path
groups=[]
tools=[]
def group(title,lines):
    groups.append(title)
    rows=lines.strip().splitlines()
    assert len(rows)==10
    for s in rows:
        name,args,*out=s.split('|')
        assert len(name)<35 and len(args)<56 and len(args.split())<=20
        tools.append((name,args,out[0] if out else 'Result'))
group('Exact integers',"""
Add  x + y|x y
Subtract  x - y|x y
Multiply  x * y|x y
Floor division  x / y|x y
Remainder  x mod y|x y
GCD|x y
LCM|x y
Bitwise AND|x y
Bitwise OR|x y
Bitwise XOR|x y
""")
group('Decimal & percent',"""
Add  x + y|x y
Subtract  x - y|x y
Multiply  x * y|x y
Divide  x / y|x y
Reciprocal  1/x|x
Absolute value|x
Percent of  x*p/100|x percent
Percent change|old new|change%
Increase by percent|x percent
Ratio  a:b = c:x|a b c|x
""")
group('Powers & logs',"""
Square  x^2|x
Square root|x
Cube root|x
Power  x^y|x y
Root  x^(1/n)|x n
Natural log|x
Common log|x
Log base b of x|x base
Exponential  e^x|x
Power  10^x|x
""")
group('Trigonometry',"""
Sine|angle
Cosine|angle
Tangent|angle
Arcsine|x
Arccosine|x
Arctangent|x
atan2(y,x)|y x
Hypotenuse|x y
Degrees to radians|degrees
Radians to degrees|radians
""")
group('Hyperbolic & angles',"""
sinh|x
cosh|x
tanh|x
asinh|x
acosh|x
atanh|x
Secant|angle
Cosecant|angle
Cotangent|angle
Right triangle from legs|x y|hypotenuse angle
""")
group('Complex arithmetic',"""
Add  z + w|ReZ ImZ ReW ImW|Real Imag
Subtract  z - w|ReZ ImZ ReW ImW|Real Imag
Multiply  z * w|ReZ ImZ ReW ImW|Real Imag
Divide  z / w|ReZ ImZ ReW ImW|Real Imag
Conjugate|ReZ ImZ|Real Imag
Reciprocal  1/z|ReZ ImZ|Real Imag
Modulus  abs(z)|ReZ ImZ
Argument  arg(z)|ReZ ImZ|angle
Cartesian to polar|ReZ ImZ|radius angle
Polar to Cartesian|radius angle|Real Imag
""")
group('Complex functions',"""
Square  z^2|ReZ ImZ|Real Imag
Principal square root|ReZ ImZ|Real Imag
Principal power  z^w|ReZ ImZ ReW ImW|Real Imag
Exponential  exp(z)|ReZ ImZ|Real Imag
Principal log  ln(z)|ReZ ImZ|Real Imag
Complex sine|ReZ ImZ|Real Imag
Complex cosine|ReZ ImZ|Real Imag
Complex tangent|ReZ ImZ|Real Imag
Complex sinh|ReZ ImZ|Real Imag
Complex cosh|ReZ ImZ|Real Imag
""")
group('Equations',"""
Linear  ax + b = 0|a b|x
Quadratic  ax^2 + bx + c = 0|a b c|Re1 Im1 Re2 Im2
System  ax+by=c, dx+ey=f|a b c d e f|x y
Intersection  mx+b = nx+c|m b n c|x y
Line through two points|x1 y1 x2 y2|slope intercept
Vertex of ax^2 + bx + c|a b c|x y
Discriminant  b^2 - 4ac|a b c
Distance and midpoint|x1 y1 x2 y2|length midX midY
Ratio  x:a = b:c|a b c|x
Exponential  a*b^x = y|a b y|x
""")
group('Matrices 2 x 2',"""
Determinant|a b c d
Inverse|a b c d|A11 A12 A21 A22
Transpose|a b c d|A11 A12 A21 A22
Trace|a b c d
Matrix sum|a b c d e f g h|A11 A12 A21 A22
Matrix difference|a b c d e f g h|A11 A12 A21 A22
Matrix product  AB|a b c d e f g h|A11 A12 A21 A22
Scale  kA|a b c d k|A11 A12 A21 A22
Multiply by column|a b c d x y|xOut yOut
Eigenvalues|a b c d|Re1 Im1 Re2 Im2
""")
group('Vectors 3D',"""
Length|x y z
Unit vector|x y z|X Y Z
Add  u + v|x y z X Y Z|X Y Z
Subtract  u - v|x y z X Y Z|X Y Z
Dot product|x y z X Y Z
Cross product|x y z X Y Z|X Y Z
Angle between vectors|x y z X Y Z|angle
Projection of u on v|x y z X Y Z|X Y Z
Scale  ku|x y z k|X Y Z
Distance|x y z X Y Z
""")
group('Statistics',"""
Summary|sample|sum mean min max
Median and range|sample|median range
Population variance and SD|sample|variance SD
Sample variance and SD|sample|variance SD
Root mean square|sample
Geometric mean|sample
Harmonic mean|sample
Linear fit  y = mx + b|pairs|slope intercept
Pearson correlation|pairs|r
Population covariance|pairs
""")
group('Counting & probability',"""
Factorial  n!|n
Permutations  nPr|n r
Combinations  nCr|n r
Binomial probability  P(X=k)|n k p
Binomial cumulative  P(X<=k)|n k p
Normal density|x mean SD
Normal cumulative  P(X<=x)|x mean SD
Poisson probability  P(X=k)|k rate
Odds to probability|for against
Independent events|pA pB|both either
""")
group('Polynomial calculus',"""
Cubic value  ax^3+bx^2+cx+d|a b c d x
Cubic derivative at x|a b c d x
Cubic integral over [l,r]|a b c d l r
Cubic table  5 values|a b c d start step|y0 y1 y2 y3 y4
Cubic root by bisection|a b c d left right|root
Quadratic value  ax^2+bx+c|a b c x
Quadratic derivative at x|a b c x
Quadratic integral over [l,r]|a b c l r
Tangent to cubic at x|a b c d x|slope intercept
Slope over cubic interval|a b c d l r
""")
group('Conversions',"""
Celsius to Fahrenheit|C
Fahrenheit to Celsius|F
Celsius to kelvin|C
Kilometres to miles|km
Miles to kilometres|mi
Kilograms to pounds|kg
Pounds to kilograms|lb
Inches to centimetres|in
Centimetres to inches|cm
Hours to seconds|hours
""")
group('Numbers & bases',"""
Decimal to binary|uint32
Decimal to octal|uint32
Decimal to hex|uint32
Binary digits to decimal|binary
Octal digits to decimal|octal
Bitwise NOT 32|uint32
Left shift 32, discard high bits|uint32 bits
Right shift 32|uint32 bits
Reduce fraction  n/d|numerator denominator|num den
Mixed fraction  n/d|numerator denominator|whole num den
""")
group('Ordered formulas',"""
(x+y)*z|x y z
x+y*z|x y z
(x-y)/(z+w)|x y z w
(x+y)^n|x y n
Weighted mean of two|x weightX y weightY
Compound growth  P(1+r/100)^n|P percent periods
Arithmetic series|first step count|last sum
Geometric series|first ratio count|last sum
Circle from radius|radius|area circumference
Sphere from radius|radius|volume area
""")
if __name__=='__main__':
    with Path('catalog.inc').open('w') as f:
        print('static const char *const groups[]={'+','.join(map(json.dumps,groups))+'};',file=f)
        print('struct form {const char *name,*args,*out;};\nstatic const struct form forms[]={',file=f)
        for row in tools:print('{'+','.join(map(json.dumps,row))+'},',file=f)
        print('};',file=f)
