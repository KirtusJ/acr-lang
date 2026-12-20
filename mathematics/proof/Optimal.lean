import Grid
import Nearest

namespace EmperorMathematics.Binary32

open EmperorMathematics.NearestEven

/-- Absolute error in the integer units of the accumulator. -/
def loss (x k : Nat) : Nat :=
  (x - point k) + (point k - x)

def candidate (x d : Nat) := origin d + roundIndex x (2^d)

theorem local_choice (x d : Nat) (hd : 149 ≤ d)
    (hlo : d = 149 ∨ 8388608 ≤ x / 2^d)
    (hhi : x / 2^d < 16777216) (k : Nat) :
    loss x (candidate x d) ≤ loss x k ∧
    (k ≠ candidate x d → loss x k = loss x (candidate x d) →
      candidate x d % 2 = 0) := by
  let u := 2^d
  let q := x / u
  let lo := origin d + q
  let y := roundIndex x u
  have hu : 0 < u := Nat.pow_pos (by decide : 0 < 2)
  have lower : d = 149 ∨ 8388608 ≤ q := hlo
  have upper : q < 16777216 := hhi
  have hy : y = q ∨ y = q + 1 := by
    unfold y roundIndex pick
    split <;> simp [q]
  have gl : point lo = q * u :=
    grid d q hd lower (by omega)
  have gr : point (lo + 1) = (q + 1) * u := by
    unfold lo
    rw [Nat.add_assoc]
    exact grid d (q + 1) hd (by omega) (by omega)
  have gy : point (candidate x d) = y * u :=
    grid d y hd (by omega) (by omega)
  have left : point lo ≤ x := by
    rw [gl]
    exact Nat.div_mul_le_self x u
  have right : x < point (lo + 1) := by
    rw [gr, Nat.mul_comm, Nat.mul_succ]
    have h := Nat.mod_add_div x u
    have hr := Nat.mod_lt x hu
    unfold q
    omega
  have err : loss x (candidate x d) = distance x u y := by
    rw [loss, gy, Nat.mul_comm, distance]
  have lerr : loss x lo = distance x u q := by
    rw [loss, gl, Nat.mul_comm, distance]
  have rerr : loss x (lo + 1) = distance x u (q + 1) := by
    rw [loss, gr, Nat.mul_comm, distance]
  have atLeft := roundIndex_spec x u hu q
  have atRight := roundIndex_spec x u hu (q + 1)
  have yl : loss x (candidate x d) ≤ loss x lo := by
    rw [err, lerr]
    exact atLeft.1
  have yr : loss x (candidate x d) ≤ loss x (lo+1) := by
    rw [err, rerr]
    exact atRight.1
  by_cases l : k < lo
  · have h := point_strict k lo l
    have h' : loss x lo < loss x k := by
      unfold loss
      omega
    omega
  by_cases r : lo+1 < k
  · have h := point_strict (lo+1) k r
    have h' : loss x (lo+1) < loss x k := by
      unfold loss
      omega
    omega
  have parity : y % 2 = 0 → candidate x d % 2 = 0 := by
    change y % 2 = 0 → (origin d + y) % 2 = 0
    unfold origin
    omega
  have hk : k = lo ∨ k = lo + 1 := by omega
  rcases hk with h | h <;> subst k
  · refine ⟨yl, fun ne he => parity (atLeft.2 ?_ ?_)⟩
    · change q ≠ y
      exact fun e => ne (congrArg (origin d + ·) e)
    · rw [lerr, err] at he
      exact he
  · refine ⟨yr, fun ne he => parity (atRight.2 ?_ ?_)⟩
    · change q+1 ≠ y
      intro e
      apply ne
      change origin d + q + 1 = origin d + y
      rw [Nat.add_assoc,e]
    · rw [rerr, err] at he
      exact he

end EmperorMathematics.Binary32
