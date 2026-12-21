fn main() {
    let mut total: i32 = 0;
    let mut i: i32 = 0;
    while i < 50_000_000 {
        total = total.wrapping_add(i);
        i += 1;
    }
    std::process::exit(total);
}
