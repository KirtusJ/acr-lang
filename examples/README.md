# Emperor programs

[Stream processing](flow/README.md) · [Missing sequence numbers](sequence/README.md) · [Binary development tools](develop/README.md) · [C and Rust source experiment](source/README.md)

The `.emp` files are complete images. The [construction example](construct/README.md) shows how one program can produce another and a separate program can check the result. The [direct programs](direct/README.md) were supplied as bytes. [Tests](../tests/examples.py) regenerate the three small examples below numerically and check their content. Diagnostic offsets point into the file.

| Image | Input | Successful execution | What the result means |
|---|---|---|---|
| answer.emp | Empty | 2 steps | Integer 42 |
| successor.emp | One byte x | 7 steps | 1 if x + 1 fits in one byte, else 0 |
| prefix.emp | Required mask r, passed mask p | 22 steps | 1 if the represented set is a prefix under the stated ordering, else 0 |

See [profile 1 programs](profile1.md) for arithmetic, sorting, ordered records and whole-pair tests.

[cursor.emp](cursor.emp) selects a runnable task. [rollback.emp](rollback.emp) tests failure after staging output. See the [firmware example](../kernel/README.md).

## Example programs for a review procedure

[Adversarial Claim Review](../spec/scope.md) is external to the language. These programs illustrate two narrow checks. Their policy choices apply only to the examples.

For the universal claim that every unsigned byte has a representable byte successor, replay the second program on all 256 inputs. It returns zero only at 255. That is a counterexample. Substitution of 254 fails the witness test. Both invocations execute successfully. Only the values differ.

The third program checks a necessary restriction of [ACR Core §6.1](https://github.com/KirtusJ/acr-protocol/blob/532032da7f9b6182f3da14076672cb0a590ec90f/method/MODULES/01_Core/SOURCE/Specification.md) and [Record Contracts §4](https://github.com/KirtusJ/acr-protocol/blob/532032da7f9b6182f3da14076672cb0a590ec90f/method/SUPPLEMENTS/Core_Conditional/Record_Contracts.md). Gate i corresponds to bit i−1. Assume canonical increasing order. The required mask includes gates 1, 5 and 6, with no positions above 6. Any prefix including the empty one is allowed. For the full procedure there is an additional requirement that all six gates be required. This fixture has no procedure field and cannot check it.

The program fills all positions below the highest pass bit by three shifts and ORs. Intersecting with r must give exactly p. The independent oracle compares explicit sequences. With m optional gates there are 4+m valid prefixes and binomial(3,m) ways of choosing those gates. This gives 44 valid pairs out of 65,536. In particular the pair 35 11 (hex) wrongly skips gate 3 and must return zero.

A repeated gate 1 and two passes occurring in reverse order can disappear in conversion to a mask. No evidence is attached to a bit. This projection cannot establish order in a real transcript, permission, review completion or the truth of a finding. No optional module is interpreted.

## Emperor Arcade

[Grid engine and Snake](arcade/README.md) combine three profile 1 images with a Linux x86-64 host and an offline browser interpreter. See the [focused review](arcade/Review.md) for test coverage and limitations.
