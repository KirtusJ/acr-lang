#![no_std]
#![forbid(unsafe_code)]

const HEADER_SIZE: usize = 16;
const CELL_SIZE: usize = 8;
const MAX_CELLS: usize = 1024;
const MAX_IMAGE: usize = HEADER_SIZE + CELL_SIZE * MAX_CELLS;
const MAX_DEPTH: usize = 16;
const MAX_IO: usize = 256;
const SCRATCH_SIZE: usize = 2048;
const LIMIT: u32 = 1_048_576;
const NONE: u32 = u32::MAX;

const RETURN: u8 = 0x00;
const IF: u8 = 0x30;
const ELSE: u8 = 0x31;
const END: u8 = 0x32;
const REPEAT: u8 = 0x33;

type Fault = (u32, u32);
type Links = [u16; MAX_CELLS];

#[derive(Clone, Copy)]
struct Cell {
    op: u8,
    x: usize,
    y: usize,
    z: usize,
    k: u32,
}

#[derive(Clone, Copy)]
struct Block {
    // An opener, or the ELSE of an IF whose first arm is complete.
    pending: u16,
    parent_cost: u32,
    first_cost: u32,
}

const EMPTY_BLOCK: Block = Block {
    pending: 0,
    parent_cost: 0,
    first_cost: 0,
};

struct Program {
    output_len: usize,
    // The observable bound, zero for profile 0.
    bound: u32,
}

fn read_u16(bytes: &[u8], at: usize) -> u16 {
    u16::from_le_bytes([bytes[at], bytes[at + 1]])
}

fn read_u32(bytes: &[u8], at: usize) -> u32 {
    u32::from_le_bytes([
        bytes[at],
        bytes[at + 1],
        bytes[at + 2],
        bytes[at + 3],
    ])
}

fn cell_offset(pc: usize) -> usize {
    HEADER_SIZE + CELL_SIZE * pc
}

// Called only after the image size and instruction count agree.
// A cell index is always bounded by the validated instruction count.
fn decode(image: &[u8], pc: usize) -> Cell {
    // Select the whole cell once. The fixed length of `cell` puts every
    // index below in bounds without a further check.
    let cell = &image[cell_offset(pc)..][..CELL_SIZE];
    Cell {
        op: cell[0],
        x: cell[1] as usize,
        y: cell[2] as usize,
        z: cell[3] as usize,
        k: read_u32(cell, 4),
    }
}

// Opcode recognition, return placement and field checks are deliberately
// separate from structure and cost checks.
fn check_cell(
    c: Cell,
    extended: bool,
    last: bool,
    at: u32,
) -> Result<(), Fault> {
    // Inclusive maxima for x, y and z, then inclusive bounds for k.
    // Every index field has a lower bound of zero.
    let (max_x, max_y, max_z, min_k, max_k):
        (usize, usize, usize, u32, u32) = match c.op {
        0x00 => (15, 0, 0, 0, 0),
        0x01 => (15, 0, 0, 0, u32::MAX),
        0x02 => (15, 15, 0, 0, 0),
        0x03 => (15, 15, 0, 0, u32::MAX),
        0x04 | 0x05 => (15, 15, 0, 0, 0),

        0x10..=0x19 => (15, 15, 15, 0, 0),

        0x20 | 0x21 => (7, 15, 15, 0, 0),
        0x22 => (15, 15, 7, 0, 0),
        0x23 => (7, 0, 0, 0, 0),

        IF if extended => (7, 0, 0, 0, 0),
        ELSE if extended => (0, 0, 0, 0, 0),
        END if extended => (1, 0, 0, 0, 0),
        REPEAT if extended => (0, 15, 0, 1, LIMIT),

        0x40..=0x45 if extended => (15, 15, 0, 0, 0),

        _ => return Err((9, at)),
    };

    if (c.op == RETURN) != last {
        return Err((10, at));
    }

    if c.x > max_x {
        return Err((11, at + 1));
    }
    if c.y > max_y {
        return Err((11, at + 2));
    }
    if c.z > max_z {
        return Err((11, at + 3));
    }
    if c.k < min_k || c.k > max_k {
        return Err((11, at + 4));
    }

    Ok(())
}

// A sequence's stored cost never exceeds LIMIT. The increment is
// computed in u64 before either checking or narrowing the result.
fn add_cost(
    current: u32,
    increment: u64,
    at: u32,
) -> Result<u32, Fault> {
    let total = current as u64 + increment;
    if total > LIMIT as u64 {
        Err((15, at))
    } else {
        Ok(total as u32)
    }
}

fn validate(
    image: &[u8],
    input_len: usize,
    budget: u32,
    links: &mut Links,
) -> Result<Program, Fault> {
    // No header or body access precedes the transport-size check.
    if image.len() < HEADER_SIZE || image.len() > MAX_IMAGE {
        return Err((1, 0));
    }

    if image[0] != 0xa7
        || image[1] != 0x43
        || image[2] != 0x52
        || image[3] != 0x1a
    {
        return Err((2, 0));
    }

    if image[4] != 1 {
        return Err((3, 4));
    }

    let extended = match image[5] {
        0 => false,
        1 => true,
        _ => return Err((4, 5)),
    };

    if read_u16(image, 6) != 0 {
        return Err((5, 6));
    }
    if read_u16(image, 14) != 0 {
        return Err((5, 14));
    }

    let count = read_u16(image, 8) as usize;

    // Bound count before using it in size arithmetic.
    if count == 0 || count > MAX_CELLS {
        return Err((6, 8));
    }
    if image.len() != cell_offset(count) {
        return Err((6, 8));
    }

    let required_input = read_u16(image, 10) as usize;
    if required_input > MAX_IO {
        return Err((7, 10));
    }

    let output_len = read_u16(image, 12) as usize;
    if output_len > MAX_IO || (!extended && output_len != 0) {
        return Err((8, 12));
    }

    let mut blocks = [EMPTY_BLOCK; MAX_DEPTH];
    let mut depth = 0usize;
    let mut cost = 0u32;

    // One u16 per cell holds an execution target, not a byte offset.
    //
    // IF:         first cell after ELSE, or after END if no ELSE
    // ELSE:       first cell after END
    // REPEAT:     first cell after END
    // END repeat: first cell after REPEAT
    //
    // No other cell needs a link. A pending IF is linked immediately
    // when its ELSE is encountered, freeing its stack entry to retain
    // the ELSE index instead.
    for pc in 0..count {
        let at = cell_offset(pc) as u32;
        let c = decode(image, pc);

        check_cell(c, extended, pc + 1 == count, at)?;

        match c.op {
            IF | REPEAT => {
                if depth == MAX_DEPTH {
                    return Err((14, at));
                }

                blocks[depth] = Block {
                    pending: pc as u16,
                    parent_cost: cost,
                    first_cost: 0,
                };
                depth += 1;
                cost = 0;
            }

            ELSE => {
                if depth == 0 {
                    return Err((14, at));
                }

                let block = &mut blocks[depth - 1];
                let pending = block.pending as usize;

                // An existing ELSE has replaced its IF in pending.
                // Consequently it cannot accept another ELSE.
                if image[cell_offset(pending)] != IF {
                    return Err((14, at));
                }

                links[pending] = (pc + 1) as u16;
                block.pending = pc as u16;
                block.first_cost = cost;
                cost = 0;
            }

            END => {
                if depth == 0 {
                    return Err((14, at));
                }

                let block = blocks[depth - 1];
                let pending = block.pending as usize;
                let opener = decode(image, pending);

                // The pending cell identifies both the kind of block
                // and whether an IF has acquired a second arm.
                let increment = match (c.x, opener.op) {
                    (0, IF) => {
                        links[pending] = (pc + 1) as u16;
                        2u64 + cost as u64
                    }

                    (0, ELSE) => {
                        links[pending] = (pc + 1) as u16;
                        let arm_cost = core::cmp::max(
                            block.first_cost,
                            cost,
                        );
                        2u64 + arm_cost as u64
                    }

                    (1, REPEAT) => {
                        links[pending] = (pc + 1) as u16;
                        links[pc] = (pending + 1) as u16;

                        1u64 + opener.k as u64 * (cost as u64 + 1)
                    }

                    _ => return Err((14, at)),
                };

                depth -= 1;
                cost = add_cost(block.parent_cost, increment, at)?;
            }

            RETURN => {
                if depth != 0 {
                    return Err((14, at));
                }
                cost = add_cost(cost, 1, at)?;
            }

            _ => {
                cost = add_cost(cost, 1, at)?;
            }
        }
    }

    // The final cell is necessarily RETURN, and its structural check
    // has established that all blocks are closed.
    //
    // Compare the supplied length as usize, without narrowing it or
    // accessing the input body, even for an overlong input slice.
    if input_len != required_input {
        return Err((12, 10));
    }

    if budget > LIMIT {
        return Err((13, NONE));
    }

    Ok(Program {
        output_len,
        bound: if extended { cost } else { 0 },
    })
}

// Keep the machine index in u64 until the complete access is known to
// fit. Neither index + width nor an unchecked index conversion is needed.
fn access_index(
    index: u64,
    width: usize,
    len: usize,
    at: u32,
) -> Result<usize, Fault> {
    if width > len || index > (len - width) as u64 {
        Err((36, at))
    } else {
        Ok(index as usize)
    }
}

// Width is determined by the validated opcode and is either 1 or 8.
fn load(
    area: &[u8],
    index: u64,
    width: usize,
    at: u32,
) -> Result<u64, Fault> {
    let pos = access_index(index, width, area.len(), at)?;

    if width == 1 {
        Ok(area[pos] as u64)
    } else {
        let mut word = [0u8; 8];
        word.copy_from_slice(&area[pos..pos + 8]);
        Ok(u64::from_le_bytes(word))
    }
}

fn store(
    area: &mut [u8],
    index: u64,
    width: usize,
    value: u64,
    at: u32,
) -> Result<(), Fault> {
    // Bounds take precedence over one-byte value representability.
    let pos = access_index(index, width, area.len(), at)?;

    if width == 1 {
        if value > u8::MAX as u64 {
            return Err((33, at));
        }
        area[pos] = value as u8;
    } else {
        area[pos..pos + 8].copy_from_slice(&value.to_le_bytes());
    }

    Ok(())
}

fn arithmetic(
    op: u8,
    left: u64,
    right: u64,
    at: u32,
) -> Result<u64, Fault> {
    match op {
        0x10 => left.checked_add(right).ok_or((33, at)),
        0x11 => left.checked_sub(right).ok_or((33, at)),
        0x12 => left.checked_mul(right).ok_or((33, at)),
        0x13 => left.checked_div(right).ok_or((34, at)),
        0x14 => left.checked_rem(right).ok_or((34, at)),

        0x15 => Ok(left & right),
        0x16 => Ok(left | right),
        0x17 => Ok(left ^ right),

        0x18 => {
            // A valid machine shift count alone does not establish
            // that the mathematical multiplication fits in u64.
            if right >= 64 {
                return Err((35, at));
            }

            let shift = right as u32;
            if left > (u64::MAX >> shift) {
                return Err((33, at));
            }

            Ok(left << shift)
        }

        0x19 => {
            if right >= 64 {
                return Err((35, at));
            }
            Ok(left >> (right as u32))
        }

        // Excluded by validation and the execution dispatch.
        _ => Err((9, at)),
    }
}

fn execute(
    image: &[u8],
    input: &[u8],
    budget: u32,
    links: &Links,
    output: &mut [u8],
    spent: &mut u32,
) -> Result<u64, Fault> {
    let mut r = [0u64; 16];
    let mut b = [false; 8];
    let mut scratch = [0u8; SCRATCH_SIZE];

    // Only live, nonzero REPEATs need runtime frames. The matching
    // END already holds the return link, so a frame needs just a count.
    let mut remaining = [0u32; MAX_DEPTH];
    let mut loop_depth = 0usize;

    let mut pc = 0usize;

    loop {
        let at = cell_offset(pc) as u32;

        // Budget exhaustion precedes every effect of this cell,
        // including any other trap it would have caused.
        if *spent == budget {
            return Err((32, at));
        }
        *spent += 1;

        let c = decode(image, pc);
        let mut next = pc + 1;

        match c.op {
            RETURN => {
                return Ok(r[c.x]);
            }

            0x01 => {
                r[c.x] = c.k as u64;
            }

            0x02 => {
                let value = r[c.y];
                r[c.x] = value;
            }

            0x03 => {
                let low = r[c.y] & 0xffff_ffff;
                let high = (c.k as u64) << 32;
                r[c.x] = high | low;
            }

            0x04 | 0x05 => {
                let index = r[c.y];
                let width = if c.op == 0x04 { 1 } else { 8 };
                let value = load(input, index, width, at)?;
                r[c.x] = value;
            }

            0x10..=0x19 => {
                let left = r[c.y];
                let right = r[c.z];
                let value = arithmetic(c.op, left, right, at)?;
                r[c.x] = value;
            }

            0x20 => {
                let left = r[c.y];
                let right = r[c.z];
                b[c.x] = left == right;
            }

            0x21 => {
                let left = r[c.y];
                let right = r[c.z];
                b[c.x] = left < right;
            }

            0x22 => {
                let value = r[c.y];
                let condition = b[c.z];
                if condition {
                    r[c.x] = value;
                }
            }

            0x23 => {
                if !b[c.x] {
                    return Err((37, at));
                }
            }

            IF => {
                if !b[c.x] {
                    next = links[pc] as usize;
                }
            }

            ELSE => {
                next = links[pc] as usize;
            }

            END => {
                if c.x == 1 {
                    // Validated nesting and the zero-count skip ensure
                    // this END has a live frame with a positive count.
                    let top = loop_depth - 1;
                    remaining[top] -= 1;

                    if remaining[top] != 0 {
                        next = links[pc] as usize;
                    } else {
                        loop_depth = top;
                    }
                }
                // END for IF simply advances. It is charged only when
                // control actually reaches this cell.
            }

            REPEAT => {
                let count = r[c.y];

                if count > c.k as u64 {
                    return Err((38, at));
                }

                if count == 0 {
                    next = links[pc] as usize;
                } else {
                    // The static block-depth bound also bounds the
                    // number of simultaneously live loop frames.
                    remaining[loop_depth] = count as u32;
                    loop_depth += 1;
                }
            }

            0x40 | 0x41 => {
                let index = r[c.y];
                let width = if c.op == 0x40 { 1 } else { 8 };
                let value = load(&scratch, index, width, at)?;
                r[c.x] = value;
            }

            0x42 | 0x43 => {
                let value = r[c.x];
                let index = r[c.y];
                let width = if c.op == 0x42 { 1 } else { 8 };
                store(&mut scratch, index, width, value, at)?;
            }

            0x44 | 0x45 => {
                let value = r[c.x];
                let index = r[c.y];
                let width = if c.op == 0x44 { 1 } else { 8 };
                store(output, index, width, value, at)?;
            }

            // Excluded by whole-image validation.
            _ => return Err((9, at)),
        }

        pc = next;
    }
}

fn put_u32(result: &mut [u8; 288], at: usize, value: u32) {
    result[at..at + 4].copy_from_slice(&value.to_le_bytes());
}

fn failure(
    fault: Fault,
    spent: u32,
    bound: u32,
) -> [u8; 288] {
    // Construct failures independently of all staged output.
    let mut result = [0u8; 288];
    put_u32(&mut result, 0, fault.0);
    put_u32(&mut result, 4, fault.1);
    put_u32(&mut result, 8, spent);
    put_u32(&mut result, 24, bound);
    result
}

/// Evaluate a binary image under Emperor profile 0 or profile 1.
///
/// The returned array is the complete little-endian observation.
/// All storage is bounded and private to this invocation.
pub fn run(image: &[u8], input: &[u8], budget: u32) -> [u8; 288] {
    let mut links = [0u16; MAX_CELLS];

    let program = match validate(image, input.len(), budget, &mut links) {
        Ok(program) => program,
        Err(fault) => return failure(fault, 0, 0),
    };

    let mut spent = 0u32;
    let mut staged = [0u8; MAX_IO];

    // Passing precisely the declared output extent makes the ordinary
    // access check enforce O rather than the physical buffer capacity.
    let value = match execute(
        image,
        input,
        budget,
        &links,
        &mut staged[..program.output_len],
        &mut spent,
    ) {
        Ok(value) => value,
        Err(fault) => return failure(fault, spent, program.bound),
    };

    let mut result = [0u8; 288];

    // Status is already zero. The reserved word at 28 and every
    // unpublished output byte remain zero.
    put_u32(&mut result, 4, NONE);
    put_u32(&mut result, 8, spent);
    put_u32(&mut result, 12, program.output_len as u32);
    result[16..24].copy_from_slice(&value.to_le_bytes());
    put_u32(&mut result, 24, program.bound);

    result[32..32 + program.output_len]
        .copy_from_slice(&staged[..program.output_len]);

    result
}
