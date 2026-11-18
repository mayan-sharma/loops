Implement `distance(strand_a, strand_b)` in `hamming.py`.

Calculate the Hamming distance between two DNA strands.

We read DNA using the letters C, A, G and T.
Two strands might look like this:

    GAGCCTACTAACGGGAT
    CATCGTAATGACGGCCT
    ^ ^ ^  ^ ^    ^^

They have 7 differences, and therefore the Hamming distance is 7.

## Implementation notes

The Hamming distance is only defined for sequences of equal length, so an attempt to calculate it between sequences of different lengths should not work.

## Details

- Return the distance as an `int`. Two empty strands have distance 0.
- When the strands have different lengths (including one empty and one not), raise
  `ValueError` with the message `"Strands must be of equal length."`.
