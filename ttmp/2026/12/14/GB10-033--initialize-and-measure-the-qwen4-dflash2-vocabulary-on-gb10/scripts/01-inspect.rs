                // One-shot verification before returning the loaded model. Nothing enters the timed loop.
                if let LinearWeight::Fp8 { codes, scales } = lm_head {
                    let mut got_ids = vec![0u32; total_len];
                    sl_ids.read(0, bytemuck::cast_slice_mut(&mut got_ids))?;
                    let mut source_codes = vec![0u8; vocab_size * h];
                    let mut source_scales = vec![0u32; vocab_size];
                    codes.read(0, &mut source_codes)?;
                    scales.read(0, bytemuck::cast_slice_mut(&mut source_scales))?;
                    let checked = CHECK_ROWS;
                    let expected: &[u32] = bytemuck::cast_slice(&full_ids);
                    let mut got_codes = vec![0u8; checked * h];
                    let mut got_scales = vec![0u32; checked];
                    sl_codes.read(0, &mut got_codes)?;
                    sl_scales.read(0, bytemuck::cast_slice_mut(&mut got_scales))?;
                    assert_eq!(got_ids, expected);
                    assert_eq!(got_ids.iter().copied().collect::<HashSet<_>>().len(), checked);
                    assert!(got_ids[checked..].iter().all(|&t| t == 0));
                    for i in 0..checked {
                        let tok = got_ids[i] as usize;
                        assert_eq!(got_scales[i], source_scales[tok], "f32 bits in row {i}");
                        assert_eq!(&got_codes[i*h..(i+1)*h], &source_codes[tok*h..(tok+1)*h], "codes in row {i}");
                    }
                    println!("CHECKED {static_len} {checked} {total_len} {h} {vocab_size} {} {}",
                        got_codes.len(), got_scales.len() * 4);
                    println!("PRIOR {:?}", &got_ids[..checked]);
                }
