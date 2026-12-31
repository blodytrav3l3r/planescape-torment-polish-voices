#[derive(Debug)]
pub struct ResourceError(pub String);

pub type Result<T> = std::result::Result<T, ResourceError>;

impl From<std::io::Error> for ResourceError {
    fn from(error: std::io::Error) -> Self {
        Self(error.to_string())
    }
}

pub fn fail(message: impl Into<String>) -> ResourceError {
    ResourceError(message.into())
}

pub fn checked_range(data: &[u8], offset: usize, length: usize, label: &str) -> Result<()> {
    let end = offset
        .checked_add(length)
        .ok_or_else(|| fail(format!("Przepełnienie offsetu: {label}.")))?;
    if end > data.len() {
        return Err(fail(format!("Niepełne dane: {label}.")));
    }
    Ok(())
}

pub fn u16_at(data: &[u8], offset: usize, label: &str) -> Result<u16> {
    checked_range(data, offset, 2, label)?;
    Ok(u16::from_le_bytes([data[offset], data[offset + 1]]))
}

pub fn u32_at(data: &[u8], offset: usize, label: &str) -> Result<u32> {
    checked_range(data, offset, 4, label)?;
    Ok(u32::from_le_bytes([
        data[offset],
        data[offset + 1],
        data[offset + 2],
        data[offset + 3],
    ]))
}

pub fn ascii_name(data: &[u8], label: &str) -> Result<String> {
    let value = std::str::from_utf8(data)
        .map_err(|error| fail(format!("Nieprawidłowa nazwa ASCII ({label}): {error}")))?;
    if !value.is_ascii() {
        return Err(fail(format!("Nieprawidłowa nazwa ASCII ({label}).")));
    }
    Ok(value.trim_end_matches('\0').to_owned())
}
