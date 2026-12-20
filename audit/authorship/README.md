# Emperor library authoring record

Original working trees from the library sessions, preserved separately from the published implementation. These are the first author's model tests, alongside the normative files used locally and copies of the example inputs. Keep this layout intact when replaying the historical comparisons. Do not install this tree over a current checkout.

* [Pilot](pilot/README.md) covers the first library, its numerical routines and frame handling.
* [Stream](stream/README.md) covers carry state, streaming and split records.
* [Packer](packer/README.md) covers generation, validation and register hazards.
* The wide multiplication candidate remains [on hold](../held/wide/). Its presence here preserves what the author supplied.

From this directory the following commands passed on a second host-side invocation with the same model implementation. This is replay evidence. It is not independent implementation agreement or a guest run.

~~~sh
python -O pilot/check.py
python -O stream/check.py
python -O packer/check.py
~~~

The shipped [library](https://github.com/KirtusJ/emperor-lang/tree/main/library) includes integration changes, the reserved producer and its separate tests. Fable authored the original material. Other contributors and scope are listed in the [project credits](https://github.com/KirtusJ/emperor-lang/blob/main/ACKNOWLEDGEMENTS.md).
