# Guided calculator index

Use the three digits from the home screen. Each comma in the example separates two Enter presses. Select 17 for a custom sequence. See [usage](../README.md).

## 01  Exact integers

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 010 | `Add  x + y` | x y | 19, 5 | Result |
| 011 | `Subtract  x - y` | x y | 19, 5 | Result |
| 012 | `Multiply  x * y` | x y | 19, 5 | Result |
| 013 | `Floor division  x / y` | x y | 19, 5 | Result |
| 014 | `Remainder  x mod y` | x y | 19, 5 | Result |
| 015 | `GCD` | x y | 19, 5 | Result |
| 016 | `LCM` | x y | 19, 5 | Result |
| 017 | `Bitwise AND` | x y | 19, 5 | Result |
| 018 | `Bitwise OR` | x y | 19, 5 | Result |
| 019 | `Bitwise XOR` | x y | 19, 5 | Result |

## 02  Decimal & percent

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 020 | `Add  x + y` | x y | 2.5, 4 | Result |
| 021 | `Subtract  x - y` | x y | 2.5, 4 | Result |
| 022 | `Multiply  x * y` | x y | 2.5, 4 | Result |
| 023 | `Divide  x / y` | x y | 2.5, 4 | Result |
| 024 | `Reciprocal  1/x` | x | 4 | Result |
| 025 | `Absolute value` | x | -3.2 | Result |
| 026 | `Percent of  x*p/100` | x percent | 250, 8 | Result |
| 027 | `Percent change` | old new | 50, 75 | change% |
| 028 | `Increase by percent` | x percent | 120, 10 | Result |
| 029 | `Ratio  a:b = c:x` | a b c | 3, 4, 20 | x |

## 03  Powers & logs

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 030 | `Square  x^2` | x | -3 | Result |
| 031 | `Square root` | x | 2 | Result |
| 032 | `Cube root` | x | -8 | Result |
| 033 | `Power  x^y` | x y | 2, 10 | Result |
| 034 | `Root  x^(1/n)` | x n | 81, 4 | Result |
| 035 | `Natural log` | x | 2 | Result |
| 036 | `Common log` | x | 1000 | Result |
| 037 | `Log base b of x` | x base | 8, 2 | Result |
| 038 | `Exponential  e^x` | x | 1 | Result |
| 039 | `Power  10^x` | x | -2 | Result |

## 04  Trigonometry

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 040 | `Sine` | angle | 30 | Result |
| 041 | `Cosine` | angle | 60 | Result |
| 042 | `Tangent` | angle | 45 | Result |
| 043 | `Arcsine` | x | .5 | Result |
| 044 | `Arccosine` | x | .5 | Result |
| 045 | `Arctangent` | x | 1 | Result |
| 046 | `atan2(y,x)` | y x | 1, -1 | Result |
| 047 | `Hypotenuse` | x y | 3, 4 | Result |
| 048 | `Degrees to radians` | degrees | 180 | Result |
| 049 | `Radians to degrees` | radians | p | Result |

## 05  Hyperbolic & angles

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 050 | `sinh` | x | 1 | Result |
| 051 | `cosh` | x | 1 | Result |
| 052 | `tanh` | x | 1 | Result |
| 053 | `asinh` | x | -2 | Result |
| 054 | `acosh` | x | 2 | Result |
| 055 | `atanh` | x | .5 | Result |
| 056 | `Secant` | angle | 60 | Result |
| 057 | `Cosecant` | angle | 30 | Result |
| 058 | `Cotangent` | angle | 45 | Result |
| 059 | `Right triangle from legs` | x y | 3, 4 | hypotenuse angle |

## 06  Complex arithmetic

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 060 | `Add  z + w` | ReZ ImZ ReW ImW | 3, 4, 1, -2 | Real Imag |
| 061 | `Subtract  z - w` | ReZ ImZ ReW ImW | 3, 4, 1, -2 | Real Imag |
| 062 | `Multiply  z * w` | ReZ ImZ ReW ImW | 3, 4, 1, -2 | Real Imag |
| 063 | `Divide  z / w` | ReZ ImZ ReW ImW | 3, 4, 1, -2 | Real Imag |
| 064 | `Conjugate` | ReZ ImZ | 3, 4 | Real Imag |
| 065 | `Reciprocal  1/z` | ReZ ImZ | 3, 4 | Real Imag |
| 066 | `Modulus  abs(z)` | ReZ ImZ | 3, 4 | Result |
| 067 | `Argument  arg(z)` | ReZ ImZ | 3, 4 | angle |
| 068 | `Cartesian to polar` | ReZ ImZ | 3, 4 | radius angle |
| 069 | `Polar to Cartesian` | radius angle | 2, 60 | Real Imag |

## 07  Complex functions

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 070 | `Square  z^2` | ReZ ImZ | 1, 2 | Real Imag |
| 071 | `Principal square root` | ReZ ImZ | -4, 0 | Real Imag |
| 072 | `Principal power  z^w` | ReZ ImZ ReW ImW | 1, 2, 1, -2 | Real Imag |
| 073 | `Exponential  exp(z)` | ReZ ImZ | 1, 2 | Real Imag |
| 074 | `Principal log  ln(z)` | ReZ ImZ | 1, 2 | Real Imag |
| 075 | `Complex sine` | ReZ ImZ | 1, 2 | Real Imag |
| 076 | `Complex cosine` | ReZ ImZ | 1, 2 | Real Imag |
| 077 | `Complex tangent` | ReZ ImZ | 1, 2 | Real Imag |
| 078 | `Complex sinh` | ReZ ImZ | 1, 2 | Real Imag |
| 079 | `Complex cosh` | ReZ ImZ | 1, 2 | Real Imag |

## 08  Equations

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 080 | `Linear  ax + b = 0` | a b | 2, -6 | x |
| 081 | `Quadratic  ax^2 + bx + c = 0` | a b c | 1, 2, 5 | Re1 Im1 Re2 Im2 |
| 082 | `System  ax+by=c, dx+ey=f` | a b c d e f | 2, 1, 5, 1, -1, 1 | x y |
| 083 | `Intersection  mx+b = nx+c` | m b n c | 1, 1, 2, 0 | x y |
| 084 | `Line through two points` | x1 y1 x2 y2 | 1, 3, 3, 7 | slope intercept |
| 085 | `Vertex of ax^2 + bx + c` | a b c | 1, -4, 1 | x y |
| 086 | `Discriminant  b^2 - 4ac` | a b c | 1, 5, 6 | Result |
| 087 | `Distance and midpoint` | x1 y1 x2 y2 | 0, 0, 3, 4 | length midX midY |
| 088 | `Ratio  x:a = b:c` | a b c | 6, 3, 2 | x |
| 089 | `Exponential  a*b^x = y` | a b y | 2, 3, 54 | x |

## 09  Matrices 2 x 2

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 090 | `Determinant` | a b c d | 1, 2, 3, 4 | Result |
| 091 | `Inverse` | a b c d | 1, 2, 3, 4 | A11 A12 A21 A22 |
| 092 | `Transpose` | a b c d | 1, 2, 3, 4 | A11 A12 A21 A22 |
| 093 | `Trace` | a b c d | 1, 2, 3, 4 | Result |
| 094 | `Matrix sum` | a b c d e f g h | 1, 2, 3, 4, 5, 6, 7, 8 | A11 A12 A21 A22 |
| 095 | `Matrix difference` | a b c d e f g h | 1, 2, 3, 4, 5, 6, 7, 8 | A11 A12 A21 A22 |
| 096 | `Matrix product  AB` | a b c d e f g h | 1, 2, 3, 4, 5, 6, 7, 8 | A11 A12 A21 A22 |
| 097 | `Scale  kA` | a b c d k | 1, 2, 3, 4, 2 | A11 A12 A21 A22 |
| 098 | `Multiply by column` | a b c d x y | 1, 2, 3, 4, 1, 2 | xOut yOut |
| 099 | `Eigenvalues` | a b c d | 0, -1, 1, 0 | Re1 Im1 Re2 Im2 |

## 10  Vectors 3D

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 100 | `Length` | x y z | 3, 4, 0 | Result |
| 101 | `Unit vector` | x y z | 3, 4, 0 | X Y Z |
| 102 | `Add  u + v` | x y z X Y Z | 1, 2, 3, 4, 5, 6 | X Y Z |
| 103 | `Subtract  u - v` | x y z X Y Z | 1, 2, 3, 4, 5, 6 | X Y Z |
| 104 | `Dot product` | x y z X Y Z | 1, 2, 3, 4, 5, 6 | Result |
| 105 | `Cross product` | x y z X Y Z | 1, 2, 3, 4, 5, 6 | X Y Z |
| 106 | `Angle between vectors` | x y z X Y Z | 1, 0, 0, 0, 1, 0 | angle |
| 107 | `Projection of u on v` | x y z X Y Z | 1, 2, 3, 1, 0, 0 | X Y Z |
| 108 | `Scale  ku` | x y z k | 1, 2, 3, 4 | X Y Z |
| 109 | `Distance` | x y z X Y Z | 0, 0, 0, 1, 2, 2 | Result |

## 11  Statistics

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 110 | `Summary` | count then sample | 3, 1, 2, 3 | sum mean min max |
| 111 | `Median and range` | count then sample | 3, 1, 2, 3 | median range |
| 112 | `Population variance and SD` | count then sample | 3, 1, 2, 3 | variance SD |
| 113 | `Sample variance and SD` | count then sample | 3, 1, 2, 3 | variance SD |
| 114 | `Root mean square` | count then sample | 3, 1, 2, 3 | Result |
| 115 | `Geometric mean` | count then sample | 3, 1, 2, 3 | Result |
| 116 | `Harmonic mean` | count then sample | 3, 1, 2, 3 | Result |
| 117 | `Linear fit  y = mx + b` | count then pairs | 3, 1, 3, 2, 5, 3, 7 | slope intercept |
| 118 | `Pearson correlation` | count then pairs | 3, 1, 3, 2, 5, 3, 7 | r |
| 119 | `Population covariance` | count then pairs | 3, 1, 3, 2, 5, 3, 7 | Result |

## 12  Counting & probability

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 120 | `Factorial  n!` | n | 5 | Result |
| 121 | `Permutations  nPr` | n r | 5, 2 | Result |
| 122 | `Combinations  nCr` | n r | 5, 2 | Result |
| 123 | `Binomial probability  P(X=k)` | n k p | 4, 2, .5 | Result |
| 124 | `Binomial cumulative  P(X<=k)` | n k p | 4, 2, .5 | Result |
| 125 | `Normal density` | x mean SD | 1, 0, 1 | Result |
| 126 | `Normal cumulative  P(X<=x)` | x mean SD | 1, 0, 1 | Result |
| 127 | `Poisson probability  P(X=k)` | k rate | 2, 3 | Result |
| 128 | `Odds to probability` | for against | 2, 3 | Result |
| 129 | `Independent events` | pA pB | .2, .4 | both either |

## 13  Polynomial calculus

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 130 | `Cubic value  ax^3+bx^2+cx+d` | a b c d x | 1, 2, 3, 4, 2 | Result |
| 131 | `Cubic derivative at x` | a b c d x | 1, 2, 3, 4, 2 | Result |
| 132 | `Cubic integral over [l,r]` | a b c d l r | 1, 0, 0, 0, 0, 2 | Result |
| 133 | `Cubic table  5 values` | a b c d start step | 1, 0, 0, 0, 0, 1 | y0 y1 y2 y3 y4 |
| 134 | `Cubic root by bisection` | a b c d left right | 1, 0, 0, -2, 0, 2 | root |
| 135 | `Quadratic value  ax^2+bx+c` | a b c x | 1, 2, 3, 2 | Result |
| 136 | `Quadratic derivative at x` | a b c x | 1, 2, 3, 2 | Result |
| 137 | `Quadratic integral over [l,r]` | a b c l r | 1, 0, 0, 0, 3 | Result |
| 138 | `Tangent to cubic at x` | a b c d x | 1, 0, 0, 0, 2 | slope intercept |
| 139 | `Slope over cubic interval` | a b c d l r | 1, 0, 0, 0, 1, 2 | Result |

## 14  Conversions

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 140 | `Celsius to Fahrenheit` | C | 0 | Result |
| 141 | `Fahrenheit to Celsius` | F | 212 | Result |
| 142 | `Celsius to kelvin` | C | 0 | Result |
| 143 | `Kilometres to miles` | km | 1.609344 | Result |
| 144 | `Miles to kilometres` | mi | 1 | Result |
| 145 | `Kilograms to pounds` | kg | 1 | Result |
| 146 | `Pounds to kilograms` | lb | 1 | Result |
| 147 | `Inches to centimetres` | in | 2 | Result |
| 148 | `Centimetres to inches` | cm | 2.54 | Result |
| 149 | `Hours to seconds` | hours | 2 | Result |

## 15  Numbers & bases

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 150 | `Decimal to binary` | uint32 | 42 | Result |
| 151 | `Decimal to octal` | uint32 | 42 | Result |
| 152 | `Decimal to hex` | uint32 | 42 | Result |
| 153 | `Binary digits to decimal` | binary | 101010 | Result |
| 154 | `Octal digits to decimal` | octal | 52 | Result |
| 155 | `Bitwise NOT 32` | uint32 | 0 | Result |
| 156 | `Left shift 32, discard high bits` | uint32 bits | 3, 4 | Result |
| 157 | `Right shift 32` | uint32 bits | 48, 4 | Result |
| 158 | `Reduce fraction  n/d` | numerator denominator | 12, 18 | num den |
| 159 | `Mixed fraction  n/d` | numerator denominator | 17, 5 | whole num den |

## 16  Ordered formulas

| Keys | Operation | Input order | Example fields | Outputs |
|---|---|---|---|---|
| 160 | `(x+y)*z` | x y z | 2, 3, 4 | Result |
| 161 | `x+y*z` | x y z | 2, 3, 4 | Result |
| 162 | `(x-y)/(z+w)` | x y z w | 5, 2, 1, 2 | Result |
| 163 | `(x+y)^n` | x y n | 2, 3, 3 | Result |
| 164 | `Weighted mean of two` | x weightX y weightY | 4, 1, 8, 3 | Result |
| 165 | `Compound growth  P(1+r/100)^n` | P percent periods | 100, 5, 2 | Result |
| 166 | `Arithmetic series` | first step count | 2, 3, 4 | last sum |
| 167 | `Geometric series` | first ratio count | 2, 3, 4 | last sum |
| 168 | `Circle from radius` | radius | 3 | area circumference |
| 169 | `Sphere from radius` | radius | 3 | volume area |
