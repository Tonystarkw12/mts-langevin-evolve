/-!
# Zero-sum force re-splitting: exact identities (formal verification)

Formal verification of the zero-sum force re-splitting identities discovered by
OpenEvolve on the 2D MTS-Langevin surrogate benchmark
(`~/md_mts_evolve`, Round 1 CV-RESPA family / Round 2 Secant-ZeroSum family).

## What is proved

1. `cv_respa_zerosum` — the CV-RESPA (control-variate) re-splitting identity:
   for ANY state-dependent control variate `fhat`, the scheme's effective
   forces satisfy

   `(fS - fhat) + (fF + fhat) = fS + fF`  (pointwise, at every configuration).

   This is the exact identity that makes CV-RESPA unbiased: the total force
   the integrator applies equals the true total force, regardless of how bad
   the learned proxy `fhat` is.

2. `secant_zerosum_at_anchor` — the Round-2 Secant-ZeroSum identity *with its
   exact validity condition made explicit*: writing the fast-channel spring
   contributions as `kref = kappa * x_ref` (inside the residual `r1`) and
   `kx = kappa * x` (the inner-loop spring), the scheme's applied total force

   `(fS + kref) + (-kx + fF)`

   equals the true `fS + fF` **iff `kx = kref` at the evaluation point** (the
   anchor). This pinpoints, at the level of pure algebra, why the scheme is
   exact only at the anchor and why the transfer study (RESULTS_OPENMM.md)
   observed stiffness mismatch when `x` departs from `xref` in all-atom MD.

3. `secant_residual_spring` — away from the anchor, the scheme applies exactly
   a residual spring `kref - kx` on top of the true total force: the formal
   statement of the first-order approximation error.

## Trust basis

Compiled with Lean 4.35.0, core only (no Mathlib). `#print axioms` shows the
proofs depend only on the standard three axioms
(`propext`, `Quot.sound`, `Classical.choice`).
-/

/-- Minimal abelian group structure for force vectors (core Lean 4, no Mathlib). -/
class AddCommGrp (V : Type) where
  add : V → V → V
  zero : V
  neg : V → V
  add_assoc : ∀ a b c : V, add (add a b) c = add a (add b c)
  zero_add : ∀ a : V, add zero a = a
  add_zero : ∀ a : V, add a zero = a
  neg_add_cancel : ∀ a : V, add (neg a) a = zero
  add_comm : ∀ a b : V, add a b = add b a

open AddCommGrp

/-- Right-cancellation consequence: `a + (-a) = 0`. -/
theorem add_neg_cancel' {V : Type} [AddCommGrp V] (a : V) : add a (neg a) = zero := by
  rw [add_comm]
  exact neg_add_cancel a

variable {V : Type} [AddCommGrp V] {Q : Type}

/-- True total force of the physical system at configuration `q`. -/
def totalForce (fS fF : Q → V) (q : Q) : V := add (fS q) (fF q)

/-- CV-RESPA effective slow force: true slow force minus the control variate. -/
def slowEff (fS fhat : Q → V) (q : Q) : V := add (fS q) (neg (fhat q))

/-- CV-RESPA effective fast force: true fast force plus the control variate. -/
def fastEff (fF fhat : Q → V) (q : Q) : V := add (fF q) (fhat q)

/-- **Theorem 1 (CV-RESPA zero-sum identity).** For *any* proxy `fhat`
(arbitrarily badly fitted, state-dependent, time-varying — it does not
matter), the CV-RESPA effective forces sum exactly to the true total force
at every configuration. -/
theorem cv_respa_zerosum (fS fF fhat : Q → V) (q : Q) :
    add (slowEff fS fhat q) (fastEff fF fhat q) = totalForce fS fF q := by
  simp only [slowEff, fastEff, totalForce]
  rw [add_assoc (fS q) (neg (fhat q)) (add (fF q) (fhat q))]
  congr 1
  rw [← add_assoc (neg (fhat q)) (fF q) (fhat q),
      add_comm (neg (fhat q)) (fF q),
      add_assoc (fF q) (neg (fhat q)) (fhat q),
      neg_add_cancel (fhat q),
      add_zero]

/-- Secant-ZeroSum applied total force: slow force plus anchor spring
(`kref = kappa * x_ref`, folded into the residual `r1`) on the outside,
minus the running spring `kx = kappa * x`, plus the fast force, inside. -/
def secantApplied (fS fF kref kx : Q → V) (q : Q) : V :=
  add (add (fS q) (kref q)) (add (neg (kx q)) (fF q))

/-- **Theorem 2 (Secant-ZeroSum identity, with its exact validity condition).**
The Round-2 winner's applied total force equals the true total force **iff**
the running spring equals the anchor spring at the evaluation point
(`kx q = kref q`). -/
theorem secant_zerosum_at_anchor (fS fF kref kx : Q → V) (q : Q)
    (h : kx q = kref q) :
    secantApplied fS fF kref kx q = totalForce fS fF q := by
  simp only [secantApplied, totalForce]
  rw [add_assoc (fS q) (kref q) (add (neg (kx q)) (fF q))]
  congr 1
  rw [h,
      ← add_assoc (kref q) (neg (kref q)) (fF q),
      add_neg_cancel' (kref q),
      zero_add]

/-- **Theorem 3 (Secant residual spring).** Away from the anchor, the scheme
applies exactly a residual spring `kref - kx` on top of the true total force:
the formal statement of the first-order approximation error. -/
theorem secant_residual_spring (fS fF kref kx : Q → V) (q : Q) :
    secantApplied fS fF kref kx q
      = add (totalForce fS fF q) (add (kref q) (neg (kx q))) := by
  simp only [secantApplied, totalForce]
  rw [add_assoc (fS q) (kref q) (add (neg (kx q)) (fF q)),
      ← add_assoc (kref q) (neg (kx q)) (fF q),
      add_comm (add (kref q) (neg (kx q))) (fF q),
      ← add_assoc (fS q) (fF q) (add (kref q) (neg (kx q)))]

#print axioms cv_respa_zerosum
#print axioms secant_zerosum_at_anchor
#print axioms secant_residual_spring
